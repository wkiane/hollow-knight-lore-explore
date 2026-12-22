"""Checagem de saúde das dependências."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

DEFAULT_TIMEOUT_S = 2.0

CheckStatus = Literal["ok", "down"]
Ping = Callable[[], Awaitable[None]]


@dataclass(frozen=True)
class Pings:
    database: Ping
    redis: Ping


async def check(ping: Ping, timeout_s: float = DEFAULT_TIMEOUT_S) -> CheckStatus:
    """Devolve só "ok" ou "down": o erro real nunca vai para a resposta."""
    task = asyncio.ensure_future(ping())
    # asyncio.wait não espera o cancelamento terminar, então o prazo vale
    # mesmo se o ping ignorar o cancelamento (asyncio.timeout esperaria).
    try:
        done, _ = await asyncio.wait({task}, timeout=timeout_s)
    finally:
        task.cancel()
    return "ok" if done and task.exception() is None else "down"
