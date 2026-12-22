from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import HTTPException
from pydantic import BaseModel

from app.config import Settings
from app.main import create_app

FRONT_ORIGIN = "http://localhost:5180"


class Item(BaseModel):
    name: str


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://u:p@127.0.0.1:1/x",
            redis_addr="127.0.0.1:1",
            cors_origins=[FRONT_ORIGIN],
        )
    )

    @app.get("/raise/{status}")
    async def raise_status(status: int) -> None:
        raise HTTPException(status, "pq: senha=segredo" if status >= 500 else "json inválido")

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("pq: senha=segredo")

    @app.post("/items")
    async def create_item(item: Item) -> Item:
        return item

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Origin": FRONT_ORIGIN}
    ) as client:
        yield client


@pytest.mark.parametrize(
    ("path", "status", "code", "message"),
    [
        ("/api/nao-existe", 404, "NOT_FOUND", "Not Found"),
        ("/health", 404, "NOT_FOUND", "Not Found"),
        ("/raise/400", 400, "BAD_REQUEST", "json inválido"),
        ("/raise/503", 503, "SERVICE_UNAVAILABLE", "erro interno"),
        ("/raise/500", 500, "INTERNAL_ERROR", "erro interno"),
        ("/boom", 500, "INTERNAL_ERROR", "erro interno"),
    ],
)
async def test_erros_no_formato_do_contrato(
    client: httpx.AsyncClient, path: str, status: int, code: str, message: str
) -> None:
    response = await client.get(path)

    assert response.status_code == status
    assert response.json() == {"error": {"code": code, "message": message}}
    # Sem CORS no erro, o frontend veria "falha de rede" em vez da mensagem.
    assert response.headers["access-control-allow-origin"] == FRONT_ORIGIN


async def test_metodo_errado_devolve_405_com_allow(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert response.headers["allow"] == "GET"


@pytest.mark.parametrize(
    ("body", "status", "code", "message"),
    [
        ("{}", 422, "VALIDATION_ERROR", "campo inválido: name"),
        ("{", 400, "BAD_REQUEST", "JSON inválido"),
    ],
    ids=["campo faltando", "json quebrado"],
)
async def test_input_invalido(
    client: httpx.AsyncClient, body: str, status: int, code: str, message: str
) -> None:
    response = await client.post(
        "/items", content=body, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == status
    assert response.json() == {"error": {"code": code, "message": message}}


async def test_cors_libera_preflight_do_frontend(client: httpx.AsyncClient) -> None:
    response = await client.options(
        "/api/health",
        headers={
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.is_success
    assert response.headers["access-control-allow-origin"] == FRONT_ORIGIN


async def test_cors_bloqueia_outra_origem(client: httpx.AsyncClient) -> None:
    response = await client.get("/raise/400", headers={"Origin": "http://evil.test"})

    assert "access-control-allow-origin" not in response.headers
