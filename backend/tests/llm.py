"""Provedor de IA falso: devolve respostas prontas e guarda o que recebeu."""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
from pydantic import SecretStr

from app.services.llm import Llm

API_KEY = "chave-de-teste"


def chunk(finish_reason: str | None = None, **delta: Any) -> str:
    body = {"choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}]}
    return f"data: {json.dumps(body, ensure_ascii=False)}\n\n"


def call_part(index: int, arguments: str, call_id: str | None = None) -> dict[str, Any]:
    """Pedaço de uma tool call: só o primeiro traz id e nome."""
    function = {"arguments": arguments} | ({"name": "search_lore"} if call_id else {})
    return {"index": index, "function": function} | ({"id": call_id} if call_id else {})


def says(*texts: str) -> str:
    return "".join(chunk(content=t) for t in texts) + chunk("stop") + "data: [DONE]\n\n"


def searches(*queries: str) -> str:
    parts = [
        call_part(i, json.dumps({"query": query}), f"call_{i}") for i, query in enumerate(queries)
    ]
    return chunk(tool_calls=parts) + chunk("tool_calls") + "data: [DONE]\n\n"


def uses(prompt_tokens: Any, completion_tokens: Any) -> str:
    """Consumo da chamada: vem antes de `says` ou `searches`, que encerram o stream."""
    usage = {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}
    return f"data: {json.dumps({'usage': usage})}\n\n"


class FakeProvider:
    def __init__(self, *replies: str | httpx.Response | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []
        self.llm = Llm(
            httpx.AsyncClient(transport=httpx.MockTransport(self._reply)),
            SecretStr(API_KEY),
            "modelo-x",
        )

    @property
    def bodies(self) -> list[Any]:
        return [json.loads(request.content) for request in self.requests]

    def _reply(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx.Response):
            return reply
        return httpx.Response(200, content=_in_pieces(reply.encode()))


async def _in_pieces(data: bytes) -> AsyncIterator[bytes]:
    # Tamanho que corta linhas e caracteres UTF-8 no meio.
    for start in range(0, len(data), 7):
        yield data[start : start + 7]
