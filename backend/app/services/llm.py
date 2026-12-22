"""Cliente do provedor de IA (formato OpenAI chat/completions, em streaming)."""

from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

URL = "https://opencode.ai/inference/go/openai/v1/chat/completions"
# O de leitura vale entre dois pedaços da resposta, não para a resposta inteira.
TIMEOUT = httpx.Timeout(60, connect=10)


class LlmError(Exception):
    """O provedor falhou ou respondeu algo inutilizável."""


class LlmLimitError(LlmError):
    """Limite de uso ou saldo do provedor esgotado."""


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
    error: Any = None


@dataclass(frozen=True)
class Llm:
    http: httpx.AsyncClient
    api_key: SecretStr
    model: str

    async def stream(
        self, session: str, messages: list[dict[str, Any]], **options: Any
    ) -> AsyncGenerator[str | ToolCall]:
        """Pedaços do texto, na ordem, e depois as tool calls já montadas."""
        try:
            async with self.http.stream(
                "POST",
                URL,
                headers={
                    "Authorization": f"Bearer {self.api_key.get_secret_value()}",
                    "User-Agent": "hollow-knight-lore-explore/0.1",
                    "x-opencode-session": session,
                },
                json={"model": self.model, "messages": messages, "stream": True, **options},
            ) as response:
                if response.status_code != 200:
                    await response.aread()
                    raise self._error(response.status_code, response.text)
                async for part in self._read(response):
                    yield part
        except (httpx.HTTPError, ValidationError) as exc:
            # Sem a mensagem nem a causa: podem trazer o header com a chave.
            raise LlmError(type(exc).__name__) from None

    async def _read(self, response: httpx.Response) -> AsyncIterator[str | ToolCall]:
        calls: dict[int, ToolCall] = {}
        finish_reason = None
        async for data in _sse_data(response):
            if data == b"[DONE]":
                break
            chunk = _Chunk.model_validate_json(data)
            if chunk.error:
                code = chunk.error.get("code") if isinstance(chunk.error, dict) else None
                raise self._error(code, str(chunk.error))
            for choice in chunk.choices:
                finish_reason = choice.finish_reason or finish_reason
                if choice.delta.content:
                    yield choice.delta.content
                for part in choice.delta.tool_calls or []:
                    call = calls.setdefault(part.index, ToolCall("", "", ""))
                    call.id = part.id or call.id
                    call.name = part.function.name or call.name
                    call.arguments += part.function.arguments or ""
        if finish_reason not in ("stop", "tool_calls"):
            raise LlmError(f"resposta incompleta: finish_reason={finish_reason}")
        for call in calls.values():
            yield call

    def _error(self, code: object, detail: str) -> LlmError:
        detail = detail.replace(self.api_key.get_secret_value(), "***")[:500]
        return (LlmLimitError if code in (402, 429) else LlmError)(f"{code}: {detail}")


def create_llm(api_key: SecretStr | None, model: str | None) -> Llm | None:
    if not api_key or not model:
        return None
    return Llm(httpx.AsyncClient(timeout=TIMEOUT), api_key, model)


async def _sse_data(response: httpx.Response) -> AsyncIterator[bytes]:
    # aiter_lines também quebraria em U+2028, que pode vir dentro do JSON.
    buffer = b""
    async for piece in response.aiter_bytes():
        *lines, buffer = (buffer + piece).split(b"\n")
        for line in lines:
            if line.startswith(b"data:"):
                yield line.removeprefix(b"data:").strip()
