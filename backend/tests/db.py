"""Banco nos testes: trechos de exemplo e sessão com tudo desfeito no fim."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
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


def passage(page: str, text: str, section: str = "Background") -> Passage:
    return Passage(
        page=page, section=section, text=text, url="https://hollowknight.wiki/w/X", revision_id=1
    )
