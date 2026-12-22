import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from tests.db import rollback_session


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        pytest.fail(f"{name} vazio: rode via `make test`")
    return value


@pytest.fixture
def test_database_url() -> str:
    return _required_env("TEST_DATABASE_URL")


@pytest.fixture
def redis_addr() -> str:
    return _required_env("REDIS_ADDR")


@pytest.fixture
async def db(test_database_url: str) -> AsyncIterator[AsyncSession]:
    async with rollback_session(test_database_url) as session:
        yield session
