import os
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from redis.asyncio import Redis
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.database import create_redis
from app.models import Conversation
from app.services.lore import replace_passages
from tests.db import passage, rollback_session


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        pytest.fail(f"{name} vazio: rode via `make test`")
    return value


@pytest.fixture(autouse=True)
def _sem_ia_real(monkeypatch: pytest.MonkeyPatch) -> None:
    """O Makefile exporta o .env: sem isto, um teste poderia usar a chave real."""
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)


@pytest.fixture
def test_database_url() -> str:
    return _required_env("TEST_DATABASE_URL")


@pytest.fixture
def redis_addr() -> str:
    return _required_env("REDIS_ADDR")


@pytest.fixture
async def redis(redis_addr: str) -> AsyncIterator[Redis]:
    client = create_redis(redis_addr)
    yield client
    await client.aclose()


@pytest.fixture
async def redis_prefix(redis: Redis) -> AsyncIterator[str]:
    """Prefixo só deste teste. O Redis é compartilhado: apaga só as chaves dele."""
    prefix = f"test_{uuid4().hex}"
    yield prefix
    async for key in redis.scan_iter(match=f"{prefix}:*", count=1000):
        await redis.delete(key)


@pytest.fixture
async def db(test_database_url: str) -> AsyncIterator[AsyncSession]:
    async with rollback_session(test_database_url) as session:
        yield session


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


@pytest.fixture
async def engine(test_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(test_database_url, pool_size=10)
    yield engine
    await engine.dispose()


@pytest.fixture
async def conversation_id(engine: AsyncEngine) -> AsyncIterator[UUID]:
    """Para testes com commit de verdade: apaga a conversa no fim."""
    id_ = uuid4()
    yield id_
    async with engine.begin() as conn:
        await conn.execute(delete(Conversation).where(Conversation.id == id_))
