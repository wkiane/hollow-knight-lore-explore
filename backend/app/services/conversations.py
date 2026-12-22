"""Conversas salvas do chat."""

import re
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Turn

MAX_PREVIOUS_TURNS = 9
MAX_LISTED = 100
MAX_TITLE = 80


class TurnConflictError(Exception):
    """O id do turno já existe em outra conversa."""


async def previous_turns(db: AsyncSession, conversation_id: UUID, turn_id: UUID) -> Sequence[Turn]:
    """Os turnos mais recentes antes de `turn_id`, que pode ser novo ou já estar salvo."""
    query = select(Turn).where(Turn.conversation_id == conversation_id)
    repeated = await db.get(Turn, turn_id)
    if repeated:
        if repeated.conversation_id != conversation_id:
            raise TurnConflictError
        query = query.where(Turn.position < repeated.position)
    turns = (await db.scalars(query.order_by(Turn.position.desc()).limit(MAX_PREVIOUS_TURNS))).all()
    # Devolve a conexão ao pool enquanto a IA escreve.
    await db.commit()
    return turns[::-1]


async def save_turn(
    db: AsyncSession,
    conversation_id: UUID,
    turn_id: UUID,
    question: str,
    answer: str,
    sources: list[dict[str, Any]],
) -> None:
    """Salva o turno, criando a conversa se for o primeiro. Um turno repetido é substituído."""
    # O Postgres não aceita NUL em texto.
    question, answer = (text.replace("\0", "\ufffd") for text in (question, answer))
    title = re.sub(r"[\r\n]+", " ", question)
    if len(title) > MAX_TITLE:
        title = title[:MAX_TITLE] + "…"

    # now() é o início da transação: com espera por outra, o horário poderia andar para trás.
    now = func.clock_timestamp()
    # O UPDATE também trava a conversa: pedidos simultâneos salvam um de cada vez.
    await db.execute(
        insert(Conversation)
        .values(id=conversation_id, title=title, updated_at=now)
        .on_conflict_do_update(index_elements=[Conversation.id], set_={"updated_at": now})
    )
    turn = insert(Turn).values(
        id=turn_id,
        conversation_id=conversation_id,
        question=question,
        answer=answer,
        sources=sources,
    )
    saved = await db.scalar(
        turn.on_conflict_do_update(
            index_elements=[Turn.id],
            set_={
                "question": turn.excluded.question,
                "answer": turn.excluded.answer,
                "sources": turn.excluded.sources,
                "updated_at": now,
            },
            where=Turn.conversation_id == conversation_id,
        ).returning(Turn.id)
    )
    if saved is None:
        await db.rollback()
        raise TurnConflictError
    await db.commit()


async def list_conversations(db: AsyncSession) -> Sequence[Conversation]:
    """Da atualizada mais recentemente para a mais antiga."""
    result = await db.scalars(
        select(Conversation).order_by(Conversation.updated_at.desc()).limit(MAX_LISTED)
    )
    return result.all()


async def get_conversation(
    db: AsyncSession, conversation_id: UUID
) -> tuple[Conversation, Sequence[Turn]] | None:
    """A conversa e os turnos dela, do primeiro ao último."""
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None:
        return None
    turns = await db.scalars(
        select(Turn).where(Turn.conversation_id == conversation_id).order_by(Turn.position)
    )
    return conversation, turns.all()


async def delete_conversation(db: AsyncSession, conversation_id: UUID) -> bool:
    """Apaga a conversa e os turnos. False se ela não existe."""
    deleted = await db.scalar(
        delete(Conversation).where(Conversation.id == conversation_id).returning(Conversation.id)
    )
    await db.commit()
    return deleted is not None
