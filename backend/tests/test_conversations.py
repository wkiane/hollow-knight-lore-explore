import asyncio
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.config import Settings
from app.database import get_session
from app.main import create_app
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
from tests.db import passage, wait_blocked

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


# Rotas


@pytest.fixture
async def client(db: AsyncSession, test_database_url: str) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        Settings(_env_file=None, database_url=test_database_url, redis_addr="127.0.0.1:1")
    )
    app.dependency_overrides[get_session] = lambda: db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_get_conversations_no_formato_do_contrato(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    conversation_id = uuid4()
    await save(db, conversation_id)

    response = await client.get("/api/conversations")

    assert response.status_code == 200
    assert list(response.json()) == ["conversations"]
    first = response.json()["conversations"][0]
    assert datetime.fromisoformat(first.pop("updated_at")).tzinfo
    assert first == {"id": str(conversation_id), "title": "Quem é o Rei Pálido?"}


async def test_get_conversation_no_formato_do_contrato(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    conversation_id = uuid4()
    first = await save(db, conversation_id, sources=[SOURCE])
    second = await save(db, conversation_id, question="E a filha?", answer="Hornet.")

    response = await client.get(f"/api/conversations/{conversation_id}")

    assert response.status_code == 200
    body = response.json()
    assert datetime.fromisoformat(body.pop("updated_at")).tzinfo
    assert body == {
        "id": str(conversation_id),
        "title": "Quem é o Rei Pálido?",
        "license": {
            "name": "CC BY-SA 3.0",
            "url": "https://creativecommons.org/licenses/by-sa/3.0/",
        },
        "turns": [
            {
                "id": str(first),
                "question": "Quem é o Rei Pálido?",
                "answer": "Um Wyrm [1].",
                "sources": [SOURCE],
            },
            {"id": str(second), "question": "E a filha?", "answer": "Hornet.", "sources": []},
        ],
    }


async def test_delete_conversation(client: httpx.AsyncClient, db: AsyncSession) -> None:
    conversation_id = uuid4()
    await save(db, conversation_id)

    response = await client.delete(f"/api/conversations/{conversation_id}")

    assert (response.status_code, response.content) == (204, b"")
    assert await get_conversation(db, conversation_id) is None


@pytest.mark.parametrize("method", ["GET", "DELETE"])
@pytest.mark.parametrize(
    ("id_", "status", "code"),
    [(str(uuid4()), 404, "NOT_FOUND"), ("abc", 422, "VALIDATION_ERROR")],
    ids=["não existe", "não é uuid"],
)
async def test_conversation_id_ruim(
    client: httpx.AsyncClient, method: str, id_: str, status: int, code: str
) -> None:
    response = await client.request(method, f"/api/conversations/{id_}")

    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"] not in ("", "Not Found")


# Concorrência: conexões separadas e commit de verdade.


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


async def hold(db: AsyncSession, conversation_id: UUID, turn_id: UUID) -> None:
    """Conversa com um turno, ainda sem commit."""
    db.add(Conversation(id=conversation_id, title="t"))
    db.add(Turn(id=turn_id, conversation_id=conversation_id, question="p", answer="r", sources=[]))
    await db.flush()


async def save_alone(engine: AsyncEngine, conversation_id: UUID, turn_id: UUID) -> None:
    async with AsyncSession(engine) as db:
        await save(db, conversation_id, turn_id)


async def test_turnos_simultaneos_ficam_na_ordem_de_chegada(
    engine: AsyncEngine, conversation_id: UUID
) -> None:
    first, second, third = uuid4(), uuid4(), uuid4()
    async with asyncio.TaskGroup() as tasks, AsyncSession(engine) as blocker:
        await hold(blocker, conversation_id, first)
        tasks.create_task(save_alone(engine, conversation_id, second))
        await wait_blocked(engine, blocker)
        tasks.create_task(save_alone(engine, conversation_id, third))
        await wait_blocked(engine, blocker, 2)
        await blocker.commit()

    async with AsyncSession(engine) as db:
        _, turns = await saved(db, conversation_id)
    assert [turn.id for turn in turns] == [first, second, third]


async def test_mesmo_turno_ao_mesmo_tempo_em_duas_conversas_so_salva_um(
    engine: AsyncEngine, conversation_id: UUID
) -> None:
    turn_id, other = uuid4(), uuid4()
    async with AsyncSession(engine) as blocker:
        await hold(blocker, conversation_id, turn_id)
        late = asyncio.create_task(save_alone(engine, other, turn_id))
        await wait_blocked(engine, blocker)
        await blocker.commit()

    with pytest.raises(TurnConflictError):
        await late

    async with AsyncSession(engine) as db:
        _, turns = await saved(db, conversation_id)
        assert [turn.id for turn in turns] == [turn_id]
        assert await delete_conversation(db, other) is False
