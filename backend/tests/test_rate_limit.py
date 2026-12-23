import asyncio
import time
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database import create_redis, get_session, ping_redis
from app.main import create_app
from app.services import rate_limit
from app.services.health import check
from app.services.rate_limit import RateLimitedError, RateLimiter, RateLimitUnavailableError
from tests.llm import FakeProvider

NOW = datetime(2026, 3, 10, 12, 0, 20, tzinfo=UTC)
TO_MIDNIGHT = 12 * 3600 - 20
IP = "1.1.1.1"

MakeLimiter = Callable[..., RateLimiter]


@pytest.fixture
def limiter(redis: Redis, redis_prefix: str) -> MakeLimiter:
    def make(per_minute: int = 100, per_day: int = 100, global_per_day: int = 100) -> RateLimiter:
        return RateLimiter(redis, redis_prefix, per_minute, per_day, global_per_day)

    return make


async def blocked(
    limiter: RateLimiter, host: str | None = IP, now: datetime = NOW
) -> tuple[str, int]:
    with pytest.raises(RateLimitedError) as exc:
        await limiter.check(host, now)
    return str(exc.value), exc.value.retry_after


async def counters(redis: Redis, prefix: str) -> dict[str, int]:
    return {
        key.decode().removeprefix(prefix): int(await redis.get(key) or 0)
        async for key in redis.scan_iter(match=f"{prefix}:*", count=1000)
    }


async def test_limite_por_minuto(limiter: MakeLimiter) -> None:
    limit = limiter(per_minute=2)
    await limit.check(IP, NOW)
    await limit.check(IP, NOW)

    assert await blocked(limit) == ("limite de perguntas por minuto atingido", 40)
    await limit.check("2.2.2.2", NOW)


async def test_virar_o_minuto_libera(limiter: MakeLimiter) -> None:
    limit = limiter(per_minute=1)
    await limit.check(IP, NOW)
    end = NOW + timedelta(seconds=40)

    assert (await blocked(limit, now=end - timedelta(microseconds=1)))[1] == 1
    await limit.check(IP, end)


async def test_limite_por_dia_e_virada_do_dia(limiter: MakeLimiter) -> None:
    limit = limiter(per_day=1)
    await limit.check(IP, NOW)
    midnight = NOW + timedelta(seconds=TO_MIDNIGHT)

    assert await blocked(limit) == ("limite de perguntas por dia atingido", TO_MIDNIGHT)
    assert (await blocked(limit, now=midnight - timedelta(seconds=1)))[1] == 1
    await limit.check("2.2.2.2", NOW)
    await limit.check(IP, midnight)


async def test_limite_global_soma_todos_os_ips(limiter: MakeLimiter) -> None:
    limit = limiter(global_per_day=2)
    await limit.check(IP, NOW)
    await limit.check("2.2.2.2", NOW)

    message = "limite diário de perguntas do site atingido"
    assert await blocked(limit, "3.3.3.3") == (message, TO_MIDNIGHT)
    await limit.check("3.3.3.3", NOW + timedelta(seconds=TO_MIDNIGHT))


async def test_retry_after_da_janela_que_termina_por_ultimo(limiter: MakeLimiter) -> None:
    limit = limiter(per_minute=1, per_day=1)
    await limit.check(IP, NOW)

    assert await blocked(limit) == ("limite de perguntas por dia atingido", TO_MIDNIGHT)


async def test_chaves_do_contrato_expiram_e_bloqueada_nao_conta(
    limiter: MakeLimiter, redis: Redis, redis_prefix: str
) -> None:
    limit = limiter(per_minute=1)
    await limit.check(IP, NOW)
    minute = f":ratelimit:ip:{IP}:min:{int(NOW.timestamp()) // 60}"
    day = f":ratelimit:ip:{IP}:day:2026-03-10"
    everyone = ":ratelimit:global:day:2026-03-10"
    expected = {minute: 1, day: 1, everyone: 1}
    assert await counters(redis, redis_prefix) == expected

    for _ in range(3):
        await blocked(limit)

    assert await counters(redis, redis_prefix) == expected
    for key, ttl in ((minute, 100), (day, TO_MIDNIGHT + 60), (everyone, TO_MIDNIGHT + 60)):
        assert ttl - 5 <= await redis.ttl(redis_prefix + key) <= ttl


@pytest.mark.parametrize(
    "limits", [{"per_minute": 5}, {"per_day": 5}, {"global_per_day": 5}], ids=str
)
async def test_simultaneas_nunca_passam_do_limite(
    limiter: MakeLimiter, redis: Redis, redis_prefix: str, limits: dict[str, int]
) -> None:
    limit = limiter(**limits)

    results = await asyncio.gather(
        *(limit.check(IP, NOW) for _ in range(40)), return_exceptions=True
    )

    assert results.count(None) == 5
    assert sum(isinstance(result, RateLimitedError) for result in results) == 35
    assert set((await counters(redis, redis_prefix)).values()) == {5}


async def test_rajada_espera_conexao_e_nao_derruba_o_redis(
    limiter: MakeLimiter, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Prazos folgados: aqui importa esperar a conexão, não a velocidade da máquina.
    monkeypatch.setattr(rate_limit, "TIMEOUT_S", 15)
    limit = limiter(per_minute=5)

    *results, health = await asyncio.gather(
        *(limit.check(IP, NOW) for _ in range(500)),
        check(lambda: ping_redis(redis), timeout_s=15),
        return_exceptions=True,
    )

    assert Counter(map(type, results)) == {type(None): 5, RateLimitedError: 495}
    assert health == "ok"


@pytest.mark.parametrize(
    ("first", "same", "other"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1"),
        ("::ffff:1.2.3.4", "1.2.3.4", "::ffff:1.2.3.5"),
        ("fe80::1%eth0", "fe80::2%eth1", "::1"),
        (None, "nao-e-ip", "1.2.3.4"),
    ],
    ids=["ipv6 por /64", "ipv4 mapeado", "ipv6 com zona", "sem ip"],
)
async def test_quem_divide_o_mesmo_limite(
    limiter: MakeLimiter, first: str | None, same: str, other: str
) -> None:
    limit = limiter(per_minute=1)
    await limit.check(first, NOW)

    await blocked(limit, same)
    await limit.check(other, NOW)


async def test_redis_fora_do_ar_bloqueia() -> None:
    client = create_redis("127.0.0.1:1")

    with pytest.raises(RateLimitUnavailableError):
        await RateLimiter(client, "test", 10, 10, 10).check(IP, NOW)


@pytest.mark.parametrize("reply", [None, [], [0, 0], [0, 0, 0, 0], [None, None, None], "000"])
async def test_resposta_inesperada_do_script_bloqueia(
    limiter: MakeLimiter,
    redis: Redis,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    reply: object,
) -> None:
    async def fake_eval(*_: object) -> object:
        return reply

    monkeypatch.setattr(redis, "eval", fake_eval)

    with pytest.raises(RateLimitUnavailableError):
        await limiter().check(IP, NOW)
    assert f"resposta inesperada do Redis: {reply!r}" in caplog.text


async def test_redis_mudo_bloqueia_em_1s() -> None:
    """Aceita a conexão TCP e nunca responde."""
    writers: list[asyncio.StreamWriter] = []

    async def silent(_: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writers.append(writer)

    server = await asyncio.start_server(silent, "127.0.0.1", 0)
    client = create_redis(f"127.0.0.1:{server.sockets[0].getsockname()[1]}")
    try:
        start = time.monotonic()
        with pytest.raises(RateLimitUnavailableError):
            await RateLimiter(client, "test", 10, 10, 10).check(IP, NOW)
        elapsed = time.monotonic() - start
    finally:
        for writer in writers:
            writer.close()
        server.close()
        await client.aclose()

    assert 0.9 < elapsed < 1.5


# Rota

FRONT_ORIGIN = "http://localhost:5180"


def app_with(redis_addr: str, prefix: str = "test", **limits: int) -> FastAPI:
    """Sem banco e sem IA: quem passa do limite recebe 503 SERVICE_UNAVAILABLE."""
    return create_app(
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://u:p@127.0.0.1:1/x",
            redis_addr=redis_addr,
            redis_prefix=prefix,
            cors_origins=[FRONT_ORIGIN],
            **limits,  # type: ignore[arg-type]
        )
    )


async def post(
    app: FastAPI, client: tuple[str, int] | None = (IP, 1), headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, client=client)  # type: ignore[arg-type]
    body = {"conversation_id": str(uuid4()), "turn_id": str(uuid4()), "question": "Quem?"}
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        return await http.post(
            "/api/chat", json=body, headers={"Origin": FRONT_ORIGIN} | (headers or {})
        )


def code_of(response: httpx.Response) -> Any:
    return response.json()["error"]["code"]


async def test_post_chat_bloqueado_antes_do_banco_e_da_ia(
    redis_addr: str, redis_prefix: str
) -> None:
    app = app_with(redis_addr, redis_prefix, chat_limit_per_day=1)
    async with app.router.lifespan_context(app):
        # Passou no limite e parou na IA, que não está configurada.
        assert code_of(await post(app)) == "SERVICE_UNAVAILABLE"

        without_llm = await post(app)
        provider = FakeProvider()
        app.state.llm = provider.llm
        with_llm = await post(app)

    for response in (without_llm, with_llm):
        assert response.status_code == 429
        assert response.json() == {
            "error": {"code": "RATE_LIMITED", "message": "limite de perguntas por dia atingido"}
        }
        assert IP not in response.text
        assert 1 <= int(response.headers["retry-after"]) <= 86400
        assert response.headers["access-control-allow-origin"] == FRONT_ORIGIN
        assert response.headers["access-control-expose-headers"] == "Retry-After"
    assert provider.requests == []


async def test_post_chat_com_redis_fora_devolve_503_proprio() -> None:
    provider = FakeProvider()
    app = app_with("127.0.0.1:1")
    app.state.llm = provider.llm

    response = await post(app)

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "RATE_LIMIT_UNAVAILABLE",
            "message": "limite de perguntas indisponível; tente mais tarde",
        }
    }
    assert response.headers["access-control-allow-origin"] == FRONT_ORIGIN
    assert provider.requests == []


async def test_post_chat_ignora_x_forwarded_for(redis_addr: str, redis_prefix: str) -> None:
    app = app_with(redis_addr, redis_prefix, chat_limit_per_day=1)
    async with app.router.lifespan_context(app):
        await post(app, headers={"X-Forwarded-For": "2.2.2.2"})

        spoofed = await post(app, headers={"X-Forwarded-For": "3.3.3.3"})
        neighbor = await post(app, client=("2.2.2.2", 1))

    assert code_of(spoofed) == "RATE_LIMITED"
    assert code_of(neighbor) == "SERVICE_UNAVAILABLE"


async def test_post_chat_sem_ip_tambem_tem_limite(redis_addr: str, redis_prefix: str) -> None:
    app = app_with(redis_addr, redis_prefix, chat_limit_per_day=1)
    async with app.router.lifespan_context(app):
        codes = [code_of(await post(app, client=None)) for _ in range(2)]

    assert codes == ["SERVICE_UNAVAILABLE", "RATE_LIMITED"]


@pytest.mark.parametrize(
    ("limits", "message"),
    [
        ({"chat_limit_per_minute": 1}, "por minuto"),
        ({"chat_limit_per_day": 1}, "por dia"),
        ({"chat_limit_global_per_day": 1}, "do site"),
    ],
    ids=str,
)
async def test_post_chat_usa_os_limites_da_config(
    redis_addr: str, redis_prefix: str, limits: dict[str, int], message: str
) -> None:
    app = app_with(redis_addr, redis_prefix, **limits)
    async with app.router.lifespan_context(app):
        # Três, e não duas: o minuto pode virar entre uma e outra.
        responses = [await post(app) for _ in range(3)]

    assert message in responses[-1].text or message in responses[-2].text


async def test_outras_rotas_nao_tem_limite(db: AsyncSession) -> None:
    app = app_with("127.0.0.1:1")
    app.dependency_overrides[get_session] = lambda: db
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        search = await http.get("/api/search", params={"q": "wyrm"})
        conversations = await http.get("/api/conversations")
        missing = await http.delete(f"/api/conversations/{uuid4()}")

    assert [r.status_code for r in (search, conversations, missing)] == [200, 200, 404]
