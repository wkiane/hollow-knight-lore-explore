"""Gravação e busca dos trechos da lore."""

import re
from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import ColumnElement, String, cast, delete, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Passage


async def replace_passages(db: AsyncSession, passages: Sequence[Passage]) -> None:
    """Troca todos os trechos de uma vez: ou entra tudo, ou nada muda."""
    await db.execute(delete(Passage))
    db.add_all(passages)
    await db.commit()


async def search_passages(db: AsyncSession, q: str, limit: int) -> Sequence[Passage]:
    """Trechos com todos os termos ou, se nenhum tiver todos, com pelo menos um."""
    # O Postgres não aceita NUL em texto.
    parsed = func.websearch_to_tsquery("english", q.replace("\0", " "))
    found = await _matching(db, parsed, func.ts_rank_cd, limit)
    if found:
        return found

    # O texto sai como `'pale' & 'king' <-> 'x' & !'y'`: sem parênteses entre os termos,
    # e nenhum termo tem espaço dentro das aspas.
    terms = re.split(r" [&|] ", await db.scalar(select(cast(parsed, String))) or "")
    wanted = [term for term in terms if not term.startswith("!")]
    excluded = [term for term in terms if term.startswith("!")]
    if len(wanted) < 2:
        return []
    any_term = " & ".join([f"({' | '.join(wanted)})", *excluded])
    # ts_rank_cd premiaria aqui a repetição de um termo só.
    return await _matching(db, cast(any_term, TSQUERY), func.ts_rank, limit)


async def _matching(
    db: AsyncSession, query: ColumnElement[Any], rank: Callable[..., Any], limit: int
) -> Sequence[Passage]:
    result = await db.scalars(
        select(Passage)
        .where(Passage.search.bool_op("@@")(query))
        .order_by(rank(Passage.search, query).desc(), Passage.id)
        .limit(limit)
    )
    return result.all()
