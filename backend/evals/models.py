"""Dados dos evals: o que é perguntado, o que volta e o que vai para o results.json."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Score = Annotated[int, Field(ge=1, le=5)]


class PastTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Text
    answer: Text


class Question(BaseModel):
    """Os campos estão explicados no topo do questions.toml."""

    model_config = ConfigDict(extra="forbid")

    id: Text
    question: Text
    expected: Text
    history: list[PastTurn] = []
    pages: list[Text] | None = None
    contains: list[Text] = []
    excludes: list[Text] = []


class Source(BaseModel):
    number: int
    page: str
    section: str
    text: str


class Check(BaseModel):
    name: str
    ok: bool
    detail: str = ""


class Finding(BaseModel):
    """Problema apontado pelo juiz: `quote` é copiado da resposta."""

    quote: str
    problem: str


class Verdict(BaseModel):
    fidelity: Score
    unsupported: list[Finding]
    language: Score
    language_errors: list[Finding]
    solved: Literal["sim", "em parte", "não"]
    # Apontamentos cujo trecho não existe na resposta.
    discarded: int = 0


class Result(BaseModel):
    model: str
    question_id: str
    repeat: int
    answer: str = ""
    error: str | None = None
    searches: list[str] = []
    sources: list[Source] = []
    checks: list[Check] = []
    seconds: float = 0
    first_text_seconds: float | None = None
    # Consumo de cada chamada, como o provedor mandou.
    usage: list[dict[str, Any]] = []
    verdict: Verdict | None = None
    judge_error: str | None = None
    judge_usage: list[dict[str, Any]] = []


class Run(BaseModel):
    started_at: str
    models: list[str]
    judge: str | None
    repeat: Annotated[int, Field(ge=1)]
    questions: list[Question]
    results: list[Result] = []
    # Modelo que não pôde ser avaliado, e por quê.
    failed_models: dict[str, str] = {}
    # Por que a rodada parou antes do fim.
    stopped: str | None = None
