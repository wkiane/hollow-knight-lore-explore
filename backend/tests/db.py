"""Sessão de banco para testes: tudo é desfeito no fim."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool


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
