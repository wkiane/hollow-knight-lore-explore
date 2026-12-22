import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from evals import run as evals_run
from evals.models import Question, Run
from evals.run import fetch_models, run_evals, unusable
from tests.llm import API_KEY, chunk, says, searches

MODELS: list[dict[str, Any]] = [
    {"id": "bom", "type": "chat", "capabilities": {"tools": {"supported": True}}},
    {"id": "outro", "type": "chat", "capabilities": {"tools": {"supported": True}}},
    {"id": "juiz", "type": "chat", "capabilities": {"tools": {"supported": True}}},
    {"id": "sem-tools", "type": "chat", "capabilities": {"tools": {"supported": False}}},
    {"id": "embedding", "type": "embedding"},
]
VERDICT = {
    "fidelity": 5,
    "unsupported": [],
    "language": 5,
    "language_errors": [],
    "solved": "sim",
}
USAGE = 'data: {"usage": {"prompt_tokens": 7, "opencode": {"allowance": 0.5}}}\n\n'

type Reply = Callable[[dict[str, Any]], str | httpx.Response]


def good(body: dict[str, Any]) -> str:
    if body["messages"][-1]["role"] == "tool":
        return USAGE + says("É um Wyrm [1].")
    return USAGE + chunk(content="Vou buscar") + searches("pale king")


def fails(status: int) -> Reply:
    return lambda body: httpx.Response(status, text=f"falhou {API_KEY}")


class Provider:
    """Responde pelo nome do modelo: a ordem das chamadas não importa."""

    def __init__(self, **replies: Reply) -> None:
        self.replies: dict[str, Reply] = {
            "bom": good,
            "outro": good,
            "juiz": lambda body: USAGE + says(json.dumps(VERDICT)),
        } | replies
        self.chats: list[httpx.Request] = []
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(self._reply))

    def called(self, model: str) -> int:
        return sum(json.loads(r.content)["model"] == model for r in self.chats)

    def _reply(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert request.headers["authorization"] == f"Bearer {API_KEY}"
            assert request.headers["user-agent"] == "hollow-knight-lore-explore/0.1"
            return httpx.Response(200, json={"data": MODELS})
        self.chats.append(request)
        body = json.loads(request.content)
        reply = self.replies[body["model"]](body)
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, text=reply)


def new_run(*models: str, questions: int = 1, judge: str | None = "juiz") -> Run:
    return Run(
        started_at="agora",
        models=list(models),
        judge=judge,
        repeat=1,
        questions=[
            Question(id=f"q{i}", question="Quem?", expected="x", pages=["The Pale King"])
            for i in range(questions)
        ],
    )


@pytest.fixture
def start(
    lore: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[Run, Provider], Any]:
    # A sessão com rollback é uma só: não pode ser usada em paralelo.
    monkeypatch.setattr(evals_run, "CONCURRENCY", 1)

    @asynccontextmanager
    async def session() -> AsyncIterator[AsyncSession]:
        yield lore

    return lambda run, provider: run_evals(
        run, provider.http, SecretStr(API_KEY), session, tmp_path
    )


def saved(tmp_path: Path) -> Run:
    return Run.model_validate_json((tmp_path / "results.json").read_text())


async def test_rodada_completa(start: Any, tmp_path: Path) -> None:
    provider = Provider()
    run = new_run("bom", "outro", questions=2)

    await start(run, provider)

    assert run == saved(tmp_path)
    assert {(r.model, r.question_id) for r in run.results} == {
        (model, question) for model in ("bom", "outro") for question in ("q0", "q1")
    }
    for result in run.results:
        assert result.answer == "É um Wyrm [1]."  # sem o rascunho de antes da busca
        assert result.searches == ["pale king"]
        assert [s.page for s in result.sources] == ["The Pale King"]
        assert all(c.ok for c in result.checks)
        assert result.first_text_seconds is not None
        assert 0 < result.first_text_seconds <= result.seconds
        assert len(result.usage) == 2
        assert result.verdict is not None
        assert len(result.judge_usage) == 1
    assert "É um Wyrm" in (tmp_path / "relatorio.html").read_text()
    # Uma sessão do provedor por conversa e uma por julgamento.
    assert len({r.headers["x-opencode-session"] for r in provider.chats}) == 8


async def test_repete_e_dispensa_o_juiz(start: Any) -> None:
    provider = Provider()
    run = new_run("bom", judge=None)
    run.repeat = 2

    await start(run, provider)

    assert [r.repeat for r in run.results] == [1, 2]
    assert provider.called("juiz") == 0


@pytest.mark.parametrize("model", ["inexistente", "sem-tools", "embedding"])
async def test_modelo_que_nao_serve_nao_gasta_cota(start: Any, model: str) -> None:
    provider = Provider()
    run = new_run(model, "bom")

    await start(run, provider)

    assert list(run.failed_models) == [model]
    assert provider.called(model) == 0
    assert [r.model for r in run.results] == ["bom"]


async def test_modelo_que_so_falha_e_abandonado_e_os_outros_seguem(start: Any) -> None:
    provider = Provider(outro=fails(400))
    run = new_run("outro", "bom", questions=5)

    await start(run, provider)

    assert provider.called("outro") == evals_run.MAX_FAILURES
    assert "400" in run.failed_models["outro"]
    assert sum(r.model == "bom" for r in run.results) == 5
    failure = next(r for r in run.results if r.model == "outro")
    assert [c.ok for c in failure.checks] == [False]
    assert failure.verdict is None


async def test_falhas_depois_de_um_acerto_nao_abandonam_o_modelo(start: Any) -> None:
    answered = 0

    def once(body: dict[str, Any]) -> str | httpx.Response:
        nonlocal answered
        answered += 1
        return good(body) if answered <= 2 else httpx.Response(500, text="caiu")

    run = new_run("bom", questions=6)
    await start(run, Provider(bom=once))

    assert len(run.results) == 6
    assert run.failed_models == {}


@pytest.mark.parametrize("limited", ["bom", "juiz"])
async def test_limite_para_e_salva(start: Any, tmp_path: Path, limited: str) -> None:
    provider = Provider(**{limited: fails(429)})
    run = new_run("bom", questions=5)

    await start(run, provider)

    assert provider.called(limited) == 1
    assert run.stopped is not None
    assert "limite" in run.stopped
    assert saved(tmp_path) == run
    # A resposta que chegou antes do limite no juiz não se perde.
    assert [r.answer for r in run.results] == (["É um Wyrm [1]."] if limited == "juiz" else [])
    assert (tmp_path / "relatorio.html").exists()


async def test_interrupcao_salva_o_que_ja_tem(start: Any, tmp_path: Path) -> None:
    judging = asyncio.Event()

    class Hanging(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            judging.set()
            await asyncio.Event().wait()
            yield b""

    run = new_run("bom", questions=2)
    provider = Provider(juiz=lambda body: httpx.Response(200, stream=Hanging()))
    task = asyncio.create_task(start(run, provider))
    async with asyncio.timeout(5):
        await judging.wait()
        # Já está no disco antes de o juiz responder.
        assert len(saved(tmp_path).results) == 1
        task.cancel()
        await task

    assert saved(tmp_path).stopped == "interrompida"
    assert (tmp_path / "relatorio.html").exists()


async def test_chave_nao_aparece(
    start: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    await start(new_run("bom", "outro"), Provider(outro=fails(500), juiz=fails(500)))

    output = capsys.readouterr()
    files = "".join((tmp_path / name).read_text() for name in ("results.json", "relatorio.html"))
    assert "falhou ***" in files
    assert API_KEY not in files + output.out + output.err


async def test_juiz_que_nao_serve_para_antes_de_gastar(start: Any) -> None:
    provider = Provider()

    with pytest.raises(ValueError, match="inexistente"):
        await start(new_run("bom", judge="inexistente"), provider)

    assert provider.chats == []


async def test_lista_de_modelos_fora_do_ar_nao_mostra_a_chave() -> None:
    http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500)))

    with pytest.raises(ValueError, match="modelos") as exc:
        await fetch_models(http, SecretStr(API_KEY))

    assert API_KEY not in repr(exc.value)


def test_modelos_que_servem() -> None:
    models = {m["id"]: m for m in MODELS}

    assert unusable("bom", models) is None
    assert unusable("embedding", models)
