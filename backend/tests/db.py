"""Banco nos testes: trechos de exemplo e sessão com tudo desfeito no fim."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.models import Passage


@asynccontextmanager
async def rollback_session(url: str) -> AsyncIterator[AsyncSession]:
    """Abre uma transação no banco de teste e faz rollback na saída.

    Um commit dentro do teste vira savepoint, então também é desfeito.
    """
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            async with AsyncSession(
                bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
            ) as session:
                yield session
            await transaction.rollback()
    finally:
        await engine.dispose()


BLOCKED = text("""
    WITH RECURSIVE waiting AS (
        SELECT CAST(:pid AS int) AS pid
        UNION
        SELECT a.pid FROM pg_stat_activity a
        JOIN waiting w ON w.pid = ANY(pg_blocking_pids(a.pid))
    )
    SELECT count(*) - 1 FROM waiting
""")


async def wait_blocked(engine: AsyncEngine, blocker: AsyncSession, count: int = 1) -> None:
    """Espera `count` conexões ficarem presas, direta ou indiretamente, em `blocker`."""
    pid = await blocker.scalar(select(func.pg_backend_pid()))
    async with asyncio.timeout(5), engine.connect() as conn:
        # Quem libera é o Postgres: não há Event para esperar.
        while (await conn.scalar(BLOCKED, {"pid": pid}) or 0) < count:  # noqa: ASYNC110
            await asyncio.sleep(0.01)


def passage(page: str, text: str, section: str = "Background") -> Passage:
    return Passage(
        page=page, section=section, text=text, url="https://hollowknight.wiki/w/X", revision_id=1
    )
