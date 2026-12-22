"""Compara modelos no chat: `make eval MODELS="a b"` e `make eval-models`."""

import argparse
import asyncio
import re
import sys
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, aclosing
from datetime import datetime
from email.utils import parsedate_to_datetime
from itertools import count
from pathlib import Path
from time import perf_counter, time
from typing import Any
from uuid import uuid4

import httpx
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import Settings
from app.models import Turn
from app.services.chat import Delta, Searching, Sources, answer
from app.services.llm import TIMEOUT, Llm, LlmError, LlmLimitError
from evals.checks import check
from evals.judge import judge
from evals.models import Check, Question, Result, Run, Source
from evals.questions import QUESTIONS_FILE, load_questions
from evals.report import notes, opencode_total, render_html, render_table

MODELS_URL = "https://opencode.ai/inference/go/v1/models"
# Dos testados com erros plantados, achou todos, seguiu o formato e foi o mais rápido dos fortes.
DEFAULT_JUDGE = "qwen4-max"
CONCURRENCY = 3
# Falhas seguidas, sem nenhum acerto, até desistir de um modelo.
MAX_FAILURES = 3
# Segundos entre as tentativas depois de um 429 passageiro.
RETRY_WAITS = (5.0, 15.0, 45.0)
# Um Retry-After maior que isto é o limite do plano, não excesso de velocidade.
MAX_WAIT = 60.0
RESULTS_DIR = Path(__file__).with_name("results")

type Models = dict[str, dict[str, Any]]
type OpenSession = Callable[[], AbstractAsyncContextManager[AsyncSession]]


async def fetch_models(http: httpx.AsyncClient, key: SecretStr) -> Models:
    try:
        response = await http.get(
            MODELS_URL,
            headers={
                "Authorization": f"Bearer {key.get_secret_value()}",
                "User-Agent": "hollow-knight-lore-explore/0.1",
            },
        )
        response.raise_for_status()
        return {model["id"]: model for model in response.json()["data"]}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        # Sem a mensagem: pode trazer o header com a chave.
        raise ValueError(f"não consegui listar os modelos: {type(exc).__name__}") from None


def unusable(name: str, models: Models, *, tools: bool = True) -> str | None:
    """Por que o modelo não serve, ou None se serve. O juiz não precisa de tools."""
    if name not in models:
        return "não está na lista do provedor (veja `make eval-models`)"
    if models[name].get("type") != "chat":
        return "não é um modelo de chat"
    if tools and not models[name].get("capabilities", {}).get("tools", {}).get("supported"):
        return "não aceita tools, que a busca usa"
    return None


async def run_evals(
    run: Run, http: httpx.AsyncClient, key: SecretStr, session: OpenSession, directory: Path
) -> None:
    """Preenche `run` e salva em `directory`, mesmo se parar no meio."""
    models = await fetch_models(http, key)
    if run.judge and (why := unusable(run.judge, models, tools=False)):
        raise ValueError(f"juiz {run.judge}: {why}")
    run.failed_models = {m: why for m in run.models if (why := unusable(m, models))}
    if len(run.failed_models) == len(run.models):
        reasons = "; ".join(f"{model}: {why}" for model, why in run.failed_models.items())
        raise ValueError(f"nenhum modelo pode ser avaliado ({reasons})")
    for model, why in run.failed_models.items():
        print(f"{model} fica de fora: {why}")
    total = (len(run.models) - len(run.failed_models)) * len(run.questions) * run.repeat
    judgings = f"{total} julgamentos (juiz: {run.judge})" if run.judge else "nenhum julgamento"
    print(f"{total} respostas e {judgings}")
    slots = asyncio.Semaphore(CONCURRENCY)
    done = count(1)

    async def one(model: str, question: Question, repeat: int) -> None:
        async with slots:
            if run.stopped or model in run.failed_models:
                return
            # Fora da resposta: uma tentativa descartada pelo 429 também gastou cota.
            usage: list[dict[str, Any]] = []
            try:
                result = await _patiently(
                    run,
                    lambda: _ask(http, key, session, model, question, repeat, usage),
                )
                run.results.append(result)
                _save(run, directory)
                if run.judge and result.error is None:
                    llm = Llm(http, key, run.judge, result.judge_usage.append)
                    result.verdict, result.judge_error = await _patiently(
                        run, lambda: judge(llm, question, result)
                    )
                    _save(run, directory)
            except LlmLimitError as exc:
                run.stopped = run.stopped or f"limite de uso atingido ({exc})"
                return
            print(f"[{next(done)}/{total}] {_progress(result)}", flush=True)
            _give_up_if_only_failing(run, model)

    try:
        async with asyncio.TaskGroup() as tasks:
            # Pergunta a pergunta: se parar no meio, os modelos têm quase o mesmo tanto.
            for repeat in range(1, run.repeat + 1):
                for question in run.questions:
                    for model in run.models:
                        tasks.create_task(one(model, question, repeat))
    except asyncio.CancelledError:
        run.stopped = "interrompida"
    finally:
        _save(run, directory)
        (directory / "relatorio.html").write_text(render_html(run), encoding="utf-8")


async def _patiently[T](run: Run, call: Callable[[], Awaitable[T]]) -> T:
    """Recomeça a chamada depois de um 429 passageiro; o limite do plano passa adiante."""
    for wait in RETRY_WAITS:
        try:
            return await call()
        except LlmLimitError as exc:
            seconds = _retry_wait(exc, wait)
            if seconds is None or run.stopped:
                raise
            print(f"muitas chamadas: nova tentativa em {seconds:.0f}s", flush=True)
            await _sleep(seconds)
            if run.stopped:  # outra resposta atingiu o limite durante a espera
                raise
    return await call()


# Nome próprio para o teste trocar sem mexer no asyncio.
_sleep = asyncio.sleep


def _retry_wait(exc: LlmLimitError, default: float) -> float | None:
    """Quanto esperar, ou None se não adianta."""
    # O LlmError começa pelo código. O limite do plano também pode vir como 429.
    detail = str(exc)
    if not detail.startswith(("429:", "rate_limit_exceeded:")) or re.search(
        r"insufficient_quota|usage.?limit", detail, re.IGNORECASE
    ):
        return None
    header = exc.retry_after or ""
    if header.isdecimal():
        seconds = float(header)
    else:
        try:
            seconds = max(0.0, parsedate_to_datetime(header).timestamp() - time())
        except ValueError:
            seconds = default
    return seconds if seconds <= MAX_WAIT else None


async def _ask(
    http: httpx.AsyncClient,
    key: SecretStr,
    session: OpenSession,
    model: str,
    question: Question,
    repeat: int,
    usage: list[dict[str, Any]],
) -> Result:
    """Uma resposta do chat, pelo mesmo caminho da rota, sem salvar a conversa."""
    result = Result(model=model, question_id=question.id, repeat=repeat)
    result.usage = usage
    llm = Llm(http, key, model, usage.append)
    turns = [Turn(question=t.question, answer=t.answer) for t in question.history]
    start = perf_counter()
    try:
        async with (
            session() as db,
            aclosing(answer(db, llm, uuid4(), turns, question.question)) as events,
        ):
            async for event in events:
                match event:
                    case Searching(query):
                        result.searches.append(query)
                        result.first_text_seconds = None  # o rascunho foi descartado
                    case Delta():
                        result.first_text_seconds = (
                            result.first_text_seconds or perf_counter() - start
                        )
                    case Sources(cited, text):
                        result.answer = text
                        result.sources = [
                            Source(number=n, page=p.page, section=p.section, text=p.text)
                            for n, p in cited.items()
                        ]
        result.seconds = perf_counter() - start
        result.checks = check(question, result.answer, result.sources)
    except LlmLimitError:
        raise
    except Exception as exc:
        result.seconds = perf_counter() - start
        # Só o LlmError garante uma mensagem sem segredos.
        result.error = str(exc) if isinstance(exc, LlmError) else type(exc).__name__
        result.checks = [Check(name="terminou sem erro", ok=False, detail=result.error)]
    return result


def _give_up_if_only_failing(run: Run, model: str) -> None:
    errors = [r.error for r in run.results if r.model == model]
    if len(errors) >= MAX_FAILURES and all(errors):
        run.failed_models[model] = f"as {len(errors)} primeiras respostas falharam ({errors[-1]})"


def _save(run: Run, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    # Troca de uma vez: uma interrupção no meio da escrita não estraga o que já estava salvo.
    temporary = directory / "results.json.tmp"
    temporary.write_text(run.model_dump_json(indent=2), encoding="utf-8")
    temporary.replace(directory / "results.json")


def _progress(result: Result) -> str:
    line = f"{result.model}  {result.question_id}  {result.seconds:.1f}s  "
    if result.error is not None:
        return f"{line}ERRO {result.error[:200]}"
    line += f"checagens {sum(c.ok for c in result.checks)}/{len(result.checks)}"
    if verdict := result.verdict:
        return (
            f"{line}  fidelidade {verdict.fidelity}  idioma {verdict.language}  "
            f"resolveu: {verdict.solved}"
        )
    return f"{line}  sem nota: {result.judge_error[:200]}" if result.judge_error else line


def _print_models(models: Models) -> None:
    print("Preço de tabela em US$ por milhão de tokens (entrada/saída). O desconto na cota do")
    print("plano varia por modelo e só aparece depois de usar.\n")
    for name, model in sorted(models.items()):
        if unusable(name, models) is None:
            price = model.get("cost", {}).get("text", {})
            cost = "/".join(str(price.get(k, {}).get("price", "?")) for k in ("input", "output"))
            print(f"{name:28} {cost:12} {model.get('name', '')}")


def new_run_from(argv: Sequence[str] | None, default_model: str | None) -> Run:
    """A rodada pedida na linha de comando. Falha com ValueError."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", default="", help="nomes separados por espaço")
    parser.add_argument("--only", default="", help="ids das perguntas, separados por vírgula")
    parser.add_argument("--judge", default="", help='modelo do juiz, ou "none"')
    parser.add_argument("--repeat", default="", help="vezes que cada pergunta é feita")
    args = parser.parse_args(argv)

    models = args.models.split() or ([default_model] if default_model else [])
    if not models:
        raise ValueError("informe MODELS ou defina LLM_MODEL no .env")
    only = args.only.replace(",", " ").split()
    if args.only and not only:
        raise ValueError("ONLY não tem nenhum id de pergunta")
    if args.repeat and not (args.repeat.isdecimal() and int(args.repeat) > 0):
        raise ValueError("REPEAT precisa ser um número inteiro maior que zero")
    return Run(
        started_at=f"{datetime.now():%d/%m/%Y %H:%M}",
        models=list(dict.fromkeys(models)),
        judge=None if args.judge == "none" else args.judge or DEFAULT_JUDGE,
        repeat=int(args.repeat or 1),
        questions=load_questions(QUESTIONS_FILE, only),
    )


def exit_code(run: Run) -> int:
    answered = any(result.error is None for result in run.results)
    return 0 if answered and not run.stopped else 1


async def _list_models(key: SecretStr) -> int:
    async with httpx.AsyncClient(timeout=TIMEOUT) as http:
        _print_models(await fetch_models(http, key))
    return 0


async def _evaluate(run: Run, key: SecretStr, database_url: str) -> int:
    # O banco é o de dev, com as conversas do usuário: o Postgres recusa qualquer escrita.
    engine = create_async_engine(
        database_url, connect_args={"options": "-c default_transaction_read_only=on"}
    )
    directory = RESULTS_DIR / f"{datetime.now():%Y-%m-%d_%H-%M-%S}"
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as http:
            await run_evals(
                run, http, key, lambda: AsyncSession(engine, expire_on_commit=False), directory
            )
    finally:
        await engine.dispose()

    print(f"\n{render_table(run)}\n")
    judge_cost = opencode_total((u for r in run.results for u in r.judge_usage), "allowance")
    if judge_cost is not None:
        print(f"Cota usada pelo juiz: US$ {judge_cost:.4f}")
    for note in notes(run):
        print(f"- {note}")
    print(f"\nRelatório: {directory / 'relatorio.html'}")
    return exit_code(run)


def main() -> None:
    try:
        settings = Settings()
        key = settings.opencode_api_key
        if key is None:
            raise ValueError("OPENCODE_API_KEY ausente no .env")
        if sys.argv[1:] == ["--list-models"]:
            sys.exit(asyncio.run(_list_models(key)))
        run = new_run_from(None, settings.llm_model)
        sys.exit(asyncio.run(_evaluate(run, key, settings.database_url)))
    except ValueError as exc:
        sys.exit(f"erro: {exc}")


if __name__ == "__main__":
    main()
