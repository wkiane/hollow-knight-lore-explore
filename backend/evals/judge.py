"""Juiz: outro modelo dá nota à resposta, sem saber quem a escreveu."""

import json
import re
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from app.services.llm import Llm, LlmError, LlmLimitError
from evals.models import Finding, Question, Result, Verdict

RUBRIC_FILE = Path(__file__).with_name("judge.txt")
ATTEMPTS = 2


class _MismatchError(Exception):
    """Nota sem apontamento que a explique, ou o contrário."""


async def judge(llm: Llm, question: Question, result: Result) -> tuple[Verdict | None, str | None]:
    """A avaliação, ou o motivo de ficar sem nota. Só LlmLimitError passa adiante."""
    # O nome do modelo avaliado fica de fora de propósito.
    material = {
        "historico": [{"pergunta": t.question, "resposta": t.answer} for t in question.history],
        "pergunta": question.question,
        "esperado": question.expected,
        "resposta": result.answer,
        "trechos_citados": [
            {"numero": s.number, "pagina": s.page, "secao": s.section, "texto": s.text}
            for s in result.sources
        ],
    }
    messages = [
        {"role": "system", "content": RUBRIC_FILE.read_text(encoding="utf-8")},
        {"role": "user", "content": json.dumps(material, ensure_ascii=False)},
    ]
    session = str(uuid4())
    error = ""
    for _ in range(ATTEMPTS):
        try:
            parts = [part async for part in llm.stream(session, messages)]
            text = "".join(part for part in parts if isinstance(part, str))
            return _parse(text, result.answer), None
        except LlmLimitError:
            raise
        except LlmError as exc:
            error = str(exc)
        except ValidationError as exc:
            error = f"fora do formato: {exc.error_count()} erro(s)"
        except _MismatchError as exc:
            error = str(exc)
    return None, error


def _parse(text: str, answer: str) -> Verdict:
    # Alguns modelos põem uma cerca ou uma frase em volta do JSON.
    found_json = re.search(r'\{\s*".*\}', text, re.DOTALL)
    verdict = Verdict.model_validate_json(found_json[0] if found_json else text)
    total = len(verdict.unsupported) + len(verdict.language_errors)
    verdict.unsupported = _real(verdict.unsupported, answer)
    verdict.language_errors = _real(verdict.language_errors, answer)
    verdict.discarded = total - len(verdict.unsupported) - len(verdict.language_errors)
    for name, score, findings in (
        ("fidelidade", verdict.fidelity, verdict.unsupported),
        ("idioma", verdict.language, verdict.language_errors),
    ):
        if (score == 5) != (not findings):
            raise _MismatchError(
                f"{name} {score} não combina com {len(findings)} apontamento(s) válido(s)"
            )
    return verdict


def _real(findings: list[Finding], answer: str) -> list[Finding]:
    """Só os apontamentos cujo trecho está mesmo na resposta."""
    return [f for f in findings if _flat(f.quote) and _flat(f.quote) in _flat(answer)]


def _flat(text: str) -> str:
    """Sem diferença de caixa, espaços ou tipo de aspas."""
    return re.sub('["“”„«»‘’]', "'", " ".join(text.split())).casefold()
