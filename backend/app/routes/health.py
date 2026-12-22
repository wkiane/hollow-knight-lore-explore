import asyncio
from functools import partial
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

from app.database import ping_postgres, ping_redis
from app.services.health import CheckStatus, Pings, check

router = APIRouter(tags=["health"])


class HealthChecks(BaseModel):
    database: CheckStatus
    redis: CheckStatus


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    checks: HealthChecks


def get_pings(request: Request) -> Pings:
    state = request.app.state
    return Pings(
        database=partial(ping_postgres, state.engine),
        redis=partial(ping_redis, state.redis),
    )


@router.get(
    "/health",
    responses={503: {"model": HealthResponse, "description": "Alguma dependência falhou"}},
)
async def show_health(
    pings: Annotated[Pings, Depends(get_pings)], response: Response
) -> HealthResponse:
    """Diz se a API está no ar e se Postgres e Redis respondem."""
    database, redis = await asyncio.gather(check(pings.database), check(pings.redis))
    healthy = database == redis == "ok"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        checks=HealthChecks(database=database, redis=redis),
    )
