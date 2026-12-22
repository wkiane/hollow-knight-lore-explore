"""Leitura do questions.toml."""

import tomllib
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from evals.models import Question

QUESTIONS_FILE = Path(__file__).with_name("questions.toml")


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[Question]


def load_questions(path: Path, only: Sequence[str] = ()) -> list[Question]:
    """Todas as perguntas, ou só as de `only`. Falha com ValueError."""
    try:
        questions = _File.model_validate(tomllib.loads(path.read_text(encoding="utf-8"))).questions
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"TOML inválido: {exc}") from None
    ids = [question.id for question in questions]
    if len(set(ids)) < len(ids):
        raise ValueError("id repetido no arquivo de perguntas")
    if unknown := set(only) - set(ids):
        raise ValueError(f"pergunta inexistente: {', '.join(sorted(unknown))}")
    return [question for question in questions if not only or question.id in only]
