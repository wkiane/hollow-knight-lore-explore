import asyncio
import time

import httpx
import pytest

from app.config import Settings
from app.main import create_app
from app.routes.health import get_pings
from app.services.health import DEFAULT_TIMEOUT_S, Ping, Pings, check

FRONT_ORIGIN = "http://localhost:5180"


async def up() -> None:
    return None


async def down() -> None:
    raise ConnectionError("dial tcp 10.0.0.1:5432: senha=segredo connection refused")


async def get_health(database: Ping, redis: Ping) -> httpx.Response:
    app = create_app(
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://u:p@127.0.0.1:1/x",
            redis_addr="127.0.0.1:1",
            cors_origins=[FRONT_ORIGIN],
        )
    )
    app.dependency_overrides[get_pings] = lambda: Pings(database=database, redis=redis)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/api/health", headers={"Origin": FRONT_ORIGIN})


@pytest.mark.parametrize(
    ("database", "redis", "status", "body"),
    [
        (up, up, 200, {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}),
        (down, up, 503, {"status": "degraded", "checks": {"database": "down", "redis": "ok"}}),
        (up, down, 503, {"status": "degraded", "checks": {"database": "ok", "redis": "down"}}),
        (down, down, 503, {"status": "degraded", "checks": {"database": "down", "redis": "down"}}),
    ],
    ids=["tudo ok", "database down", "redis down", "ambos down"],
)
async def test_health(database: Ping, redis: Ping, status: int, body: dict[str, object]) -> None:
    response = await get_health(database, redis)

    assert response.status_code == status
    assert response.json() == body
    # O 503 também precisa de CORS, senão o frontend não consegue ler o corpo.
    assert response.headers["access-control-allow-origin"] == FRONT_ORIGIN


async def test_nao_expoe_erro_interno() -> None:
    response = await get_health(down, down)

    assert "segredo" not in response.text
    assert "5432" not in response.text


def test_timeout_padrao_de_2s() -> None:
    assert DEFAULT_TIMEOUT_S == 2


async def test_ping_que_ignora_cancelamento_fica_down_no_prazo() -> None:
    release = asyncio.Event()

    async def stuck() -> None:
        while not release.is_set():
            try:
                await release.wait()
            except asyncio.CancelledError:
                continue

    start = time.monotonic()
    result = await check(stuck, timeout_s=0.1)
    elapsed = time.monotonic() - start
    release.set()

    assert result == "down"
    assert elapsed < 0.5


async def test_checks_rodam_em_paralelo() -> None:
    both_started = asyncio.Barrier(2)

    async def waits_for_the_other() -> None:
        await both_started.wait()

    response = await get_health(waits_for_the_other, waits_for_the_other)

    assert response.status_code == 200


async def test_api_sobe_com_dependencias_fora_do_ar() -> None:
    app = create_app(
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://u:p@127.0.0.1:1/x",
            redis_addr="127.0.0.1:1",
        )
    )
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        response = await client.get("/api/health")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "down", "redis": "down"}
