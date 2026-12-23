"""Limite de perguntas: janelas fixas em UTC, contadas no Redis."""

import asyncio
import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from ipaddress import IPv6Network, ip_address

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

TIMEOUT_S = 1.0
TTL_MARGIN = timedelta(minutes=1)

# Atômico: só incrementa se nenhuma janela estourou, então pergunta bloqueada não conta.
# Devolve 1 para cada janela estourada.
CHECK_SCRIPT = """
local blocked, any = {}, false
for i, key in ipairs(KEYS) do
  local full = tonumber(redis.call('GET', key) or '0') >= tonumber(ARGV[i])
  blocked[i] = full and 1 or 0
  any = any or full
end
if not any then
  for i, key in ipairs(KEYS) do
    redis.call('INCR', key)
    redis.call('EXPIRE', key, ARGV[#KEYS + i])
  end
end
return blocked
"""


class RateLimitedError(Exception):
    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class RateLimitUnavailableError(Exception):
    """O Redis falhou ou demorou: sem contar, a pergunta não passa."""


@dataclass(frozen=True)
class RateLimiter:
    redis: Redis
    prefix: str
    per_minute: int
    per_day: int
    global_per_day: int

    async def check(self, host: str | None, now: datetime) -> None:
        """Conta a pergunta ou levanta o erro que a bloqueia. `now` é em UTC."""
        client = _client_id(host)
        end_minute = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        end_day = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        day = f"day:{now:%Y-%m-%d}"
        minute = f"min:{int(now.timestamp()) // 60}"
        # (chave, limite, tempo até o fim, mensagem)
        windows = [
            (
                f"{self.prefix}:ratelimit:ip:{client}:{minute}",
                self.per_minute,
                end_minute - now,
                "limite de perguntas por minuto atingido",
            ),
            (
                f"{self.prefix}:ratelimit:ip:{client}:{day}",
                self.per_day,
                end_day - now,
                "limite de perguntas por dia atingido",
            ),
            (
                f"{self.prefix}:ratelimit:global:{day}",
                self.global_per_day,
                end_day - now,
                "limite diário de perguntas do site atingido",
            ),
        ]
        keys = [key for key, *_ in windows]
        limits = [limit for _, limit, *_ in windows]
        ttls = [_seconds(left + TTL_MARGIN) for _, _, left, _ in windows]
        try:
            async with asyncio.timeout(TIMEOUT_S):
                blocked = await self.redis.eval(CHECK_SCRIPT, len(keys), *keys, *limits, *ttls)
        except (RedisError, OSError) as exc:  # TimeoutError é OSError
            logger.error("limite de perguntas indisponível: %r", exc)
            raise RateLimitUnavailableError from exc
        if (
            not isinstance(blocked, list)
            or len(blocked) != len(windows)
            or any(hit not in (0, 1) for hit in blocked)
        ):
            logger.error("limite de perguntas: resposta inesperada do Redis: %r", blocked)
            raise RateLimitUnavailableError

        full = [
            (left, message)
            for (_, _, left, message), hit in zip(windows, blocked, strict=True)
            if hit
        ]
        if full:
            left, message = max(full, key=lambda window: window[0])
            raise RateLimitedError(message, _seconds(left))


def _seconds(left: timedelta) -> int:
    return math.ceil(left.total_seconds())


def _client_id(host: str | None) -> str:
    """IPv6 vai por /64: um cliente costuma ter o bloco inteiro."""
    try:
        ip = ip_address(host or "")
    except ValueError:
        return "unknown"  # sem IP, todos dividem um limite só
    if ip.version == 4:
        return str(ip)
    return str(ip.ipv4_mapped or IPv6Network((int(ip), 64), strict=False))
