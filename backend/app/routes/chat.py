import logging
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.routes.search import License, SearchResult
from app.services.chat import Delta, Searching, Sources, answer
from app.services.llm import Llm, LlmLimitError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["lore"])


class UserMessage(BaseModel):
    role: Literal["user"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AssistantMessage(BaseModel):
    role: Literal["assistant"]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


type Message = Annotated[UserMessage | AssistantMessage, Field(discriminator="role")]


class ChatRequest(BaseModel):
    conversation_id: UUID
    messages: Annotated[list[Message], Field(min_length=1, max_length=20)]

    @field_validator("messages")
    @classmethod
    def _alternate(cls, messages: list[Message]) -> list[Message]:
        roles = [message.role for message in messages]
        if (
            roles != [("user", "assistant")[i % 2] for i in range(len(roles))]
            or len(roles) % 2 == 0
        ):
            raise ValueError("alterne user e assistant, começando e terminando em user")
        return messages


class Source(SearchResult):
    number: int


def get_llm(request: Request) -> Llm:
    llm: Llm | None = request.app.state.llm
    if llm is None:
        raise HTTPException(503, "OPENCODE_API_KEY ou LLM_MODEL ausente")
    return llm


@router.post("/chat", response_class=EventSourceResponse)
async def chat(
    body: ChatRequest,
    llm: Annotated[Llm, Depends(get_llm)],
    db: Annotated[AsyncSession, Depends(get_session)],
) -> AsyncIterator[ServerSentEvent]:
    """Responde uma pergunta sobre a lore, em streaming."""
    history = [message.model_dump() for message in body.messages]
    try:
        async with aclosing(answer(db, llm, str(body.conversation_id), history)) as events:
            async for event in events:
                match event:
                    case Searching(query):
                        yield ServerSentEvent(event="searching", data={"query": query})
                    case Delta(text):
                        yield ServerSentEvent(event="delta", data={"text": text})
                    case Sources(cited):
                        sources = [
                            Source(number=n, **SearchResult.model_validate(p).model_dump())
                            for n, p in cited.items()
                        ]
                        yield ServerSentEvent(
                            event="sources", data={"license": License(), "sources": sources}
                        )
        yield ServerSentEvent(event="done", data={})
    except LlmLimitError as exc:
        logger.warning("limite da IA: %s", exc)
        yield _error("LLM_LIMIT", "limite de uso da IA atingido; tente mais tarde")
    except Exception:
        logger.exception("falha no chat")
        yield _error("LLM_ERROR", "a IA não conseguiu responder; tente de novo")


def _error(code: str, message: str) -> ServerSentEvent:
    return ServerSentEvent(event="error", data={"error": {"code": code, "message": message}})
