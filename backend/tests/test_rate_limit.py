import asyncio
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from redis.asyncio import Redis

from app.database import create_redis
from app.services.rate_limit import RateLimitedError, RateLimiter, RateLimitUnavailableError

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
