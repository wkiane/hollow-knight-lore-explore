from datetime import datetime
from typing import Any, TypedDict
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Usage(TypedDict):
    """Tokens gastos numa resposta."""

    input_tokens: int
    output_tokens: int


class Conversation(Base):
    """Conversa do chat. O id vem do cliente."""

    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Turn(Base):
    """Uma pergunta e a resposta dela. O id vem do cliente."""

    __tablename__ = "turns"
    __table_args__ = (Index("ix_turns_conversation_id_position", "conversation_id", "position"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    # Ordem de chegada: ao contrário de um horário, nunca empata.
    position: Mapped[int] = mapped_column(BigInteger, Identity(always=True))
    question: Mapped[str]
    answer: Mapped[str]
    # Cópia, e não FK: import-wiki apaga e recria os trechos.
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # NULL: o provedor não informou, ou o turno é de antes da coluna.
    usage: Mapped[Usage | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
