import asyncio
import time

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import ArgumentError

from app.database import create_engine, create_redis, ping_postgres, ping_redis
from app.services.health import check


async def test_postgres_responde(test_database_url: str) -> None:
    engine = create_engine(test_database_url)
    try:
        await ping_postgres(engine)
    finally:
        await engine.dispose()


async def test_postgres_fora_do_ar_so_falha_no_ping() -> None:
    engine = create_engine("postgresql+psycopg://u:p@127.0.0.1:1/x?sslmode=disable")

    with pytest.raises(Exception, match="127.0.0.1"):
        await ping_postgres(engine)


def test_url_malformada_falha_sem_mostrar_a_senha() -> None:
    with pytest.raises(ArgumentError) as exc:
        create_engine("isto-nao-e-url:segredo")

    assert "segredo" not in str(exc.value)


async def test_redis_responde(redis_addr: str) -> None:
    client = create_redis(redis_addr)
    try:
        await ping_redis(client)
    finally:
        await client.aclose()


async def test_fechar_o_cliente_fecha_as_conexoes_do_pool(redis_addr: str) -> None:
    client = create_redis(redis_addr)
    await ping_redis(client)
    connection = await client.connection_pool.get_connection()  # type: ignore[no-untyped-call]
    assert connection.is_connected

    await client.aclose()

    assert not connection.is_connected


async def test_redis_fora_do_ar_falha() -> None:
    client = create_redis("127.0.0.1:1")

    with pytest.raises(RedisConnectionError):
        await ping_redis(client)


async def test_servidores_mudos_ficam_down_dentro_do_timeout() -> None:
    """Aceitam a conexão TCP e nunca respondem."""
    writers: list[asyncio.StreamWriter] = []

    async def silent(_: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writers.append(writer)

    server = await asyncio.start_server(silent, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    client = create_redis(f"127.0.0.1:{port}")
    engine = create_engine(f"postgresql+psycopg://u:p@127.0.0.1:{port}/x")
    try:
        start = time.monotonic()
        results = await asyncio.gather(
            check(lambda: ping_redis(client), timeout_s=0.2),
            check(lambda: ping_postgres(engine), timeout_s=0.2),
        )
        elapsed = time.monotonic() - start
    finally:
        for writer in writers:
            writer.close()
        server.close()
        await client.aclose()
        await engine.dispose()

    assert all(result == "down" for result in results)
    assert elapsed < 1
