from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.services.lore import search_passages

router = APIRouter(tags=["lore"])


class License(BaseModel):
    name: str = "CC BY-SA 3.0"
    url: str = "https://creativecommons.org/licenses/by-sa/3.0/"


class SearchResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    page: str
    section: str
    text: str
    url: str
    revision_id: int


class SearchResponse(BaseModel):
    license: License
    results: list[SearchResult]


@router.get("/search")
async def search(
    db: Annotated[AsyncSession, Depends(get_session)],
    q: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100), Query()
    ],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> SearchResponse:
    """Busca trechos da lore por termos em inglês."""
    passages = await search_passages(db, q, limit)
    return SearchResponse(
        license=License(), results=[SearchResult.model_validate(p) for p in passages]
    )
