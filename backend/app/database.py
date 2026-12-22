"""Conexões com Postgres e Redis.

As duas são preguiçosas: a API sobe mesmo com elas fora do ar, e o
/api/health mostra qual caiu.
"""

from collections.abc import AsyncIterator

from fastapi import Request
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine


def create_engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(request.app.state.engine, expire_on_commit=False) as session:
        yield session


async def ping_postgres(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


def create_redis(addr: str) -> Redis:
    return Redis.from_url(f"redis://{addr}")


async def ping_redis(client: Redis) -> None:
    await client.ping()
