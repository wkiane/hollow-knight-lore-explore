from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings
from app.database import create_engine, create_redis
from app.errors import register_error_handling
from app.routes import chat, conversations, health, search
from app.services.llm import create_llm
from app.services.rate_limit import RateLimiter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if app.state.llm:
        await app.state.llm.http.aclose()
    await app.state.redis.aclose()
    await app.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="Hollow Knight Lore Explore", lifespan=lifespan)
    app.state.engine = create_engine(settings.database_url)
    app.state.redis = create_redis(settings.redis_addr)
    app.state.llm = create_llm(settings.opencode_api_key, settings.llm_model)
    app.state.rate_limiter = RateLimiter(
        app.state.redis,
        settings.redis_prefix,
        settings.chat_limit_per_minute,
        settings.chat_limit_per_day,
        settings.chat_limit_global_per_day,
    )

    register_error_handling(app)
    # Por último: o middleware adicionado por último é o mais externo.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After"],
    )

    api = APIRouter(prefix="/api")
    api.include_router(health.router)
    api.include_router(search.router)
    api.include_router(chat.router)
    api.include_router(conversations.router)
    app.include_router(api)
    return app
