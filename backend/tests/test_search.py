from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database import get_session
from app.main import create_app
from app.models import Passage
from app.services.lore import replace_passages, search_passages


def passage(page: str, text: str, section: str = "Background") -> Passage:
    return Passage(
        page=page, section=section, text=text, url="https://hollowknight.wiki/w/X", revision_id=1
    )


@pytest.fixture
async def lore(db: AsyncSession) -> AsyncSession:
    await replace_passages(
        db,
        [
            passage("Hornet", "She is the daughter of the Pale King."),
            passage("The Pale King", "An ancient Wyrm who transformed."),
            passage("Myla", "She sings while mining crystals."),
        ],
    )
    return db


async def test_titulo_da_pagina_pesa_mais_que_o_texto(lore: AsyncSession) -> None:
    results = await search_passages(lore, "pale king", limit=10)

    assert [r.page for r in results] == ["The Pale King", "Hornet"]


async def test_busca_ignora_flexao_da_palavra(lore: AsyncSession) -> None:
    assert [r.page for r in await search_passages(lore, "crystal mines", limit=10)] == ["Myla"]


async def test_busca_sem_resultado_e_com_sintaxe_estranha(lore: AsyncSession) -> None:
    assert await search_passages(lore, "silksong", limit=10) == []
    assert await search_passages(lore, "'\"&|!(:*", limit=10) == []


async def test_sem_trecho_com_todos_os_termos_devolve_os_que_tem_algum(lore: AsyncSession) -> None:
    results = await search_passages(lore, "wyrm crystals silksong", limit=10)

    assert {r.page for r in results} == {"The Pale King", "Myla"}


async def test_trecho_com_todos_os_termos_dispensa_os_parciais(lore: AsyncSession) -> None:
    assert [r.page for r in await search_passages(lore, "daughter king", limit=10)] == ["Hornet"]


async def test_busca_parcial_ordena_por_relevancia(lore: AsyncSession) -> None:
    results = await search_passages(lore, "pale king daughter wyrm", limit=10)

    assert [r.page for r in results] == ["The Pale King", "Hornet"]


@pytest.mark.parametrize(
    ("q", "pages"),
    [
        ("crystals silksong -wyrm", ["Myla"]),
        ("wyrm silksong -ancient", []),
        ('king silksong -"pale king"', []),
        ('"king pale" crystals', ["Myla"]),
        ('"king pale"', []),
        ("silksong -wyrm", []),
        ("the of", []),
        ("crystals\x00silksong", ["Myla"]),
    ],
)
async def test_busca_parcial_respeita_negacao_e_frase(
    lore: AsyncSession, q: str, pages: list[str]
) -> None:
    assert [r.page for r in await search_passages(lore, q, limit=10)] == pages


async def test_reimportar_substitui_em_vez_de_duplicar(lore: AsyncSession) -> None:
    await replace_passages(lore, [passage("Myla", "She sings.")])

    assert len(await search_passages(lore, "sings", limit=10)) == 1
    assert await search_passages(lore, "wyrm", limit=10) == []


@pytest.fixture
async def client(lore: AsyncSession, test_database_url: str) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        Settings(_env_file=None, database_url=test_database_url, redis_addr="127.0.0.1:1")
    )
    app.dependency_overrides[get_session] = lambda: lore
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_get_search_no_formato_do_contrato(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/search", params={"q": " wyrm ", "limit": 1})

    assert response.status_code == 200
    body = response.json()
    assert body["license"] == {
        "name": "CC BY-SA 3.0",
        "url": "https://creativecommons.org/licenses/by-sa/3.0/",
    }
    [result] = body["results"]
    assert isinstance(result.pop("id"), int)
    assert result == {
        "page": "The Pale King",
        "section": "Background",
        "text": "An ancient Wyrm who transformed.",
        "url": "https://hollowknight.wiki/w/X",
        "revision_id": 1,
    }


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"q": "a"},
        {"q": "    "},
        {"q": "a" * 101},
        {"q": "wyrm", "limit": "0"},
        {"q": "wyrm", "limit": "51"},
    ],
)
async def test_get_search_input_invalido(client: httpx.AsyncClient, params: dict[str, str]) -> None:
    response = await client.get("/api/search", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
