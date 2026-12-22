from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models import Usage
from app.routes.chat import Source
from app.routes.search import License
from app.services import conversations as service

router = APIRouter(prefix="/conversations", tags=["conversations"])

NOT_FOUND = "conversa não encontrada"


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    updated_at: datetime


class ConversationList(BaseModel):
    conversations: list[ConversationSummary]


class SavedTurn(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    question: str
    answer: str
    sources: list[Source]
    usage: Usage | None


class ConversationDetail(ConversationSummary):
    license: License
    turns: list[SavedTurn]


@router.get("")
async def list_conversations(
    db: Annotated[AsyncSession, Depends(get_session)],
) -> ConversationList:
    """Lista as conversas salvas, da mais recente para a mais antiga."""
    found = await service.list_conversations(db)
    return ConversationList(conversations=[ConversationSummary.model_validate(c) for c in found])


@router.get("/{conversation_id}")
async def show_conversation(
    conversation_id: UUID, db: Annotated[AsyncSession, Depends(get_session)]
) -> ConversationDetail:
    """Uma conversa com todos os turnos."""
    found = await service.get_conversation(db, conversation_id)
    if found is None:
        raise HTTPException(404, NOT_FOUND)
    conversation, turns = found
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        updated_at=conversation.updated_at,
        license=License(),
        turns=[SavedTurn.model_validate(turn) for turn in turns],
    )


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: UUID, db: Annotated[AsyncSession, Depends(get_session)]
) -> None:
    """Apaga a conversa e os turnos dela."""
    if not await service.delete_conversation(db, conversation_id):
        raise HTTPException(404, NOT_FOUND)
