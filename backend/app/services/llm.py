"""Cliente do provedor de IA (formato OpenAI chat/completions, em streaming)."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

URL = "https://opencode.ai/inference/go/openai/v1/chat/completions"
# O de leitura vale entre dois pedaços da resposta, não para a resposta inteira.
TIMEOUT = httpx.Timeout(60, connect=10)
TOTAL_TIMEOUT_S = 120.0

LIMIT_CODES = (402, 429, "402", "429", "rate_limit_exceeded", "insufficient_quota")


class LlmError(Exception):
    """O provedor falhou ou respondeu algo inutilizável."""


class LlmLimitError(LlmError):
    """Limite de uso ou saldo do provedor esgotado."""

    # Header Retry-After, como veio.
    retry_after: str | None = None


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


class _Function(BaseModel):
    name: str | None = None
    arguments: str | None = None


class _ToolCallPart(BaseModel):
    index: int
    id: str | None = None
    function: _Function = _Function()


class _Delta(BaseModel):
    content: str | None = None
    tool_calls: list[_ToolCallPart] | None = None


class _Choice(BaseModel):
    delta: _Delta = _Delta()
    finish_reason: str | None = None


class _Chunk(BaseModel):
    choices: list[_Choice] = []
    usage: Any = None
    error: Any = None


@dataclass(frozen=True)
class Llm:
    http: httpx.AsyncClient
    api_key: SecretStr
    model: str
    # Recebe o consumo de cada chamada, no formato do provedor. Só os evals usam.
    on_usage: Callable[[dict[str, Any]], None] | None = None

    async def stream(
        self, session: str, messages: list[dict[str, Any]], **options: Any
    ) -> AsyncGenerator[str | ToolCall]:
        """Pedaços do texto, na ordem, e depois as tool calls já montadas."""
        request = self.http.build_request(
            "POST",
            URL,
            headers={
                "Authorization": f"Bearer {self.api_key.get_secret_value()}",
                "User-Agent": "hollow-knight-lore-explore/0.1",
                "x-opencode-session": session,
            },
            json={"model": self.model, "messages": messages, "stream": True, **options},
        )
        # O prazo envolve só cada espera, nunca um yield: num yield, ele cancelaria quem consome.
        deadline = asyncio.get_running_loop().time() + TOTAL_TIMEOUT_S
        try:
            async with asyncio.timeout_at(deadline):
                response = await self.http.send(request, stream=True)
            try:
                if response.status_code != 200:
                    async with asyncio.timeout_at(deadline):
                        await response.aread()
                    error = self._error(response.status_code, response.text)
                    if isinstance(error, LlmLimitError):
                        error.retry_after = response.headers.get("Retry-After")
                    raise error
                async for part in self._read(response, deadline):
                    yield part
            finally:
                await response.aclose()
        except (httpx.HTTPError, ValidationError, TimeoutError) as exc:
            # Sem a mensagem nem a causa: podem trazer o header com a chave.
            raise LlmError(type(exc).__name__) from None

    async def _read(
        self, response: httpx.Response, deadline: float
    ) -> AsyncIterator[str | ToolCall]:
        calls: dict[int, ToolCall] = {}
        finish_reason = usage = None
        async for data in _sse_data(response, deadline):
            if data == b"[DONE]":
                break
            chunk = _Chunk.model_validate_json(data)
            if chunk.error:
                code = chunk.error.get("code") if isinstance(chunk.error, dict) else None
                raise self._error(code, str(chunk.error))
            usage = chunk.usage or usage
            for choice in chunk.choices:
                finish_reason = choice.finish_reason or finish_reason
                if choice.delta.content:
                    yield choice.delta.content
                for part in choice.delta.tool_calls or []:
                    call = calls.setdefault(part.index, ToolCall("", "", ""))
                    call.id = part.id or call.id
                    call.name = part.function.name or call.name
                    call.arguments += part.function.arguments or ""
        if self.on_usage and isinstance(usage, dict):
            self.on_usage(usage)
        if finish_reason not in ("stop", "tool_calls"):
            raise LlmError(f"resposta incompleta: finish_reason={finish_reason}")
        for call in calls.values():
            yield call

    def _error(self, code: object, detail: str) -> LlmError:
        detail = detail.replace(self.api_key.get_secret_value(), "***")[:500]
        return (LlmLimitError if code in LIMIT_CODES else LlmError)(f"{code}: {detail}")


def create_llm(api_key: SecretStr | None, model: str | None) -> Llm | None:
    if not api_key or not model:
        return None
    return Llm(httpx.AsyncClient(timeout=TIMEOUT), api_key, model)


async def _sse_data(response: httpx.Response, deadline: float) -> AsyncIterator[bytes]:
    # aiter_lines também quebraria em U+2028, que pode vir dentro do JSON.
    buffer = b""
    pieces = response.aiter_bytes()
    while True:
        async with asyncio.timeout_at(deadline):
            piece = await anext(pieces, None)
        if piece is None:
            return
        *lines, buffer = (buffer + piece).split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                yield line.removeprefix(b"data:").strip()
