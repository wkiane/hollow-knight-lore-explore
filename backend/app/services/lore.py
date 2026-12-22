"""Gravação e busca dos trechos da lore."""

from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Passage


async def replace_passages(db: AsyncSession, passages: Sequence[Passage]) -> None:
    """Troca todos os trechos de uma vez: ou entra tudo, ou nada muda."""
    await db.execute(delete(Passage))
    db.add_all(passages)
    await db.commit()


async def search_passages(db: AsyncSession, q: str, limit: int) -> Sequence[Passage]:
    query = func.websearch_to_tsquery("english", q)
    result = await db.scalars(
        select(Passage)
        .where(Passage.search.bool_op("@@")(query))
        .order_by(func.ts_rank_cd(Passage.search, query).desc(), Passage.id)
        .limit(limit)
    )
    return result.all()
