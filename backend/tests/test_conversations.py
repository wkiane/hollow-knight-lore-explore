import asyncio
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, event, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.models import Conversation, Turn
from app.services.conversations import (
    TurnConflictError,
    delete_conversation,
    get_conversation,
    list_conversations,
    previous_turns,
    save_turn,
)
from app.services.lore import replace_passages
from tests.db import passage

SOURCE = {
    "number": 1,
    "id": 7,
    "page": "The Pale King",
    "section": "Background",
    "text": "An ancient Wyrm who transformed.",
    "url": "https://hollowknight.wiki/w/X",
    "revision_id": 1,
}


async def save(
    db: AsyncSession,
    conversation_id: UUID,
    turn_id: UUID | None = None,
    question: str = "Quem é o Rei Pálido?",
    answer: str = "Um Wyrm [1].",
    sources: list[dict[str, Any]] | None = None,
) -> UUID:
    turn_id = turn_id or uuid4()
    await save_turn(db, conversation_id, turn_id, question, answer, sources or [])
    return turn_id


async def saved(db: AsyncSession, conversation_id: UUID) -> tuple[Conversation, list[Turn]]:
    found = await get_conversation(db, conversation_id)
    assert found
    conversation, turns = found
    return conversation, list(turns)


async def test_primeiro_turno_cria_a_conversa(db: AsyncSession) -> None:
    conversation_id = uuid4()

    turn_id = await save(db, conversation_id, sources=[SOURCE])

    conversation, [turn] = await saved(db, conversation_id)
    assert (conversation.id, conversation.title) == (conversation_id, "Quem é o Rei Pálido?")
    assert conversation.updated_at.tzinfo
    assert (turn.id, turn.question, turn.answer) == (
        turn_id,
        "Quem é o Rei Pálido?",
        "Um Wyrm [1].",
    )
    assert turn.sources == [SOURCE]


async def test_turnos_na_ordem_e_titulo_da_primeira_pergunta(db: AsyncSession) -> None:
    conversation_id = uuid4()

    ids = [await save(db, conversation_id, question=f"p{i}") for i in range(12)]

    conversation, turns = await saved(db, conversation_id)
    assert [turn.id for turn in turns] == ids
    assert conversation.title == "p0"


async def test_mesmo_turno_substitui_e_mantem_a_posicao(db: AsyncSession) -> None:
    conversation_id = uuid4()
    first = await save(db, conversation_id, answer="velha", sources=[SOURCE])
    second = await save(db, conversation_id)

    await save(db, conversation_id, first, question="outra", answer="nova")

    _, turns = await saved(db, conversation_id)
    assert [turn.id for turn in turns] == [first, second]
    assert (turns[0].question, turns[0].answer, turns[0].sources) == ("outra", "nova", [])


async def test_turno_de_outra_conversa_nao_e_alterado_nem_cria_conversa(db: AsyncSession) -> None:
    owner, other = uuid4(), uuid4()
    turn_id = await save(db, owner)

    with pytest.raises(TurnConflictError):
        await save(db, other, turn_id, answer="invasora")

    assert await get_conversation(db, other) is None
    _, [turn] = await saved(db, owner)
    assert turn.answer == "Um Wyrm [1]."


@pytest.mark.parametrize(
    ("question", "title"),
    [
        ("a" * 80, "a" * 80),
        ("a" * 81, "a" * 80 + "…"),
        ("quem\r\né\n\nele", "quem é ele"),
    ],
    ids=["80", "81", "quebras de linha"],
)
async def test_titulo(db: AsyncSession, question: str, title: str) -> None:
    conversation_id = uuid4()

    await save(db, conversation_id, question=question)

    conversation, [turn] = await saved(db, conversation_id)
    assert conversation.title == title
    assert turn.question == question


async def test_nul_na_pergunta_e_na_resposta(db: AsyncSession) -> None:
    conversation_id = uuid4()

    await save(db, conversation_id, question="a\0b", answer="c\0d")

    conversation, [turn] = await saved(db, conversation_id)
    assert (conversation.title, turn.question, turn.answer) == ("a\ufffdb", "a\ufffdb", "c\ufffdd")


async def test_reimportar_a_wiki_nao_altera_fontes_salvas(lore: AsyncSession) -> None:
    conversation_id = uuid4()
    await save(lore, conversation_id, sources=[SOURCE])

    await replace_passages(lore, [passage("Myla", "She sings.")])

    _, [turn] = await saved(lore, conversation_id)
    assert turn.sources == [SOURCE]


async def test_previous_turns_devolve_os_9_mais_recentes_em_ordem(db: AsyncSession) -> None:
    conversation_id = uuid4()
    for i in range(11):
        await save(db, conversation_id, question=f"p{i}")

    turns = await previous_turns(db, conversation_id, uuid4())

    assert [turn.question for turn in turns] == [f"p{i}" for i in range(2, 11)]


async def test_previous_turns_ao_repetir_traz_so_os_anteriores_a_ele(db: AsyncSession) -> None:
    conversation_id = uuid4()
    ids = [await save(db, conversation_id, question=f"p{i}") for i in range(3)]

    assert [t.question for t in await previous_turns(db, conversation_id, ids[1])] == ["p0"]


async def test_previous_turns_conversa_nova_e_turno_de_outra(db: AsyncSession) -> None:
    turn_id = await save(db, uuid4())

    assert await previous_turns(db, uuid4(), uuid4()) == []
    with pytest.raises(TurnConflictError):
        await previous_turns(db, uuid4(), turn_id)


async def test_lista_da_mais_recente_para_a_mais_antiga(db: AsyncSession) -> None:
    first, second = uuid4(), uuid4()
    turn_id = await save(db, first)
    await save(db, second)
    assert [c.id for c in (await list_conversations(db))[:2]] == [second, first]

    await save(db, first, turn_id)

    assert [c.id for c in (await list_conversations(db))[:2]] == [first, second]


async def test_lista_no_maximo_100_em_uma_consulta(db: AsyncSession) -> None:
    for _ in range(101):
        await save(db, uuid4())
    queries: list[str] = []
    connection = (await db.connection()).sync_connection
    event.listen(connection, "before_cursor_execute", lambda *args: queries.append(args[2]))

    assert len(await list_conversations(db)) == 100

    [query] = [q for q in queries if q.startswith("SELECT")]
    assert "turns" not in query


async def test_apagar_leva_os_turnos_e_so_os_dela(db: AsyncSession) -> None:
    conversation_id, other = uuid4(), uuid4()
    await save(db, conversation_id)
    await save(db, other)

    assert await delete_conversation(db, conversation_id) is True

    assert await get_conversation(db, conversation_id) is None
    count = select(func.count()).where(Turn.conversation_id == conversation_id)
    assert await db.scalar(count) == 0
    await saved(db, other)
    assert await delete_conversation(db, conversation_id) is False


# Concorrência: conexões separadas e commit de verdade, então a limpeza é pelo id.


@pytest.fixture
async def engine(test_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(test_database_url, pool_size=10)
    yield engine
    await engine.dispose()


@pytest.fixture
async def conversation_id(engine: AsyncEngine) -> AsyncIterator[UUID]:
    id_ = uuid4()
    yield id_
    async with engine.begin() as conn:
        await conn.execute(delete(Conversation).where(Conversation.id == id_))


async def save_together(engine: AsyncEngine, conversation_id: UUID, turn_ids: list[UUID]) -> None:
    async def one(turn_id: UUID) -> None:
        async with AsyncSession(engine) as db:
            await save(db, conversation_id, turn_id)

    await asyncio.gather(*map(one, turn_ids))


async def test_turnos_simultaneos_em_conversa_nova_sao_todos_salvos(
    engine: AsyncEngine, conversation_id: UUID
) -> None:
    ids = [uuid4() for _ in range(10)]

    await save_together(engine, conversation_id, ids)

    async with AsyncSession(engine) as db:
        _, turns = await saved(db, conversation_id)
    assert {turn.id for turn in turns} == set(ids)
    assert len({turn.position for turn in turns}) == 10


async def test_mesmo_turno_simultaneo_nao_duplica(
    engine: AsyncEngine, conversation_id: UUID
) -> None:
    await save_together(engine, conversation_id, [uuid4()] * 10)

    async with AsyncSession(engine) as db:
        _, turns = await saved(db, conversation_id)
    assert len(turns) == 1
