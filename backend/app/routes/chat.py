import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import aclosing
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.errors import ApiError
from app.models import Turn
from app.routes.search import License, SearchResult
from app.services.chat import Delta, Searching, Sources, answer
from app.services.conversations import TurnConflictError, previous_turns, save_turn
from app.services.llm import Llm, LlmLimitError
from app.services.rate_limit import RateLimitedError, RateLimiter, RateLimitUnavailableError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["lore"])


class ChatRequest(BaseModel):
    conversation_id: UUID
    turn_id: UUID
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]


class Source(SearchResult):
    number: int


async def limit_questions(request: Request) -> None:
    limiter: RateLimiter = request.app.state.rate_limiter
    # O IP da conexão: X-Forwarded-For pode ser falsificado.
    host = request.client.host if request.client else None
    try:
        await limiter.check(host, datetime.now(UTC))
    except RateLimitedError as exc:
        headers = {"Retry-After": str(exc.retry_after)}
        raise ApiError(429, "RATE_LIMITED", str(exc), headers) from None
    except RateLimitUnavailableError:
        message = "limite de perguntas indisponível; tente mais tarde"
        raise ApiError(503, "RATE_LIMIT_UNAVAILABLE", message) from None


def get_llm(request: Request) -> Llm:
    llm: Llm | None = request.app.state.llm
    if llm is None:
        raise HTTPException(503, "OPENCODE_API_KEY ou LLM_MODEL ausente")
    return llm


async def get_previous_turns(
    body: ChatRequest, db: Annotated[AsyncSession, Depends(get_session)]
) -> tuple[datetime | None, Sequence[Turn]]:
    # Dependência, e não parte da rota: depois que o stream começa não dá para devolver 409.
    try:
        return await previous_turns(db, body.conversation_id, body.turn_id)
    except TurnConflictError:
        raise HTTPException(409, "turn_id já existe em outra conversa") from None


# `dependencies` roda antes das dependências dos parâmetros: bloqueada não toca no banco nem na IA.
@router.post("/chat", response_class=EventSourceResponse, dependencies=[Depends(limit_questions)])
async def chat(
    body: ChatRequest,
    llm: Annotated[Llm, Depends(get_llm)],
    previous: Annotated[tuple[datetime | None, Sequence[Turn]], Depends(get_previous_turns)],
    db: Annotated[AsyncSession, Depends(get_session)],
) -> AsyncIterator[ServerSentEvent]:
    """Responde uma pergunta sobre a lore, em streaming, e salva o turno."""
    created_at, turns = previous
    try:
        async with aclosing(answer(db, llm, body.conversation_id, turns, body.question)) as events:
            async for event in events:
                match event:
                    case Searching(query):
                        yield ServerSentEvent(event="searching", data={"query": query})
                    case Delta(text):
                        yield ServerSentEvent(event="delta", data={"text": text})
                    case Sources(cited, text, usage):
                        sources = [
                            Source(number=n, **SearchResult.model_validate(p).model_dump())
                            for n, p in cited.items()
                        ]
                        yield ServerSentEvent(
                            event="sources", data={"license": License(), "sources": sources}
                        )
                        await save_turn(
                            db,
                            body.conversation_id,
                            body.turn_id,
                            body.question,
                            text,
                            [source.model_dump() for source in sources],
                            created_at,
                            usage,
                        )
                        yield ServerSentEvent(event="done", data={"usage": usage})
    except LlmLimitError as exc:
        logger.warning("limite da IA: %s", exc)
        yield _error("LLM_LIMIT", "limite de uso da IA atingido; tente mais tarde")
    except Exception:
        logger.exception("falha no chat")
        yield _error("LLM_ERROR", "a IA não conseguiu responder; tente de novo")


def _error(code: str, message: str) -> ServerSentEvent:
    return ServerSentEvent(event="error", data={"error": {"code": code, "message": message}})
