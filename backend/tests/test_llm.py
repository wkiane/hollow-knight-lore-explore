import asyncio
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any

import httpx
import pytest

from app.services import llm
from app.services.llm import LlmError, LlmLimitError, ToolCall
from tests.llm import API_KEY, FakeProvider, call_part, chunk, says


async def complete(provider: FakeProvider) -> list[str | ToolCall]:
    messages = [{"role": "user", "content": "oi"}]
    return [part async for part in provider.llm.stream("conversa-1", messages, tools=[])]


async def test_envia_autenticacao_modelo_e_sessao() -> None:
    provider = FakeProvider(says("oi"))

    await complete(provider)

    [request] = provider.requests
    assert str(request.url) == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {API_KEY}"
    assert request.headers["user-agent"] == "hollow-knight-lore-explore/0.1"
    assert request.headers["x-opencode-session"] == "conversa-1"
    [body] = provider.bodies
    assert body["model"] == "modelo-x"
    assert body["stream"] is True


async def test_devolve_o_texto_sem_o_raciocinio() -> None:
    provider = FakeProvider(chunk(reasoning_content="segredo") + says("É o ", "Rei\u2028Pálido"))

    assert await complete(provider) == ["É o ", "Rei\u2028Pálido"]


async def test_avisa_so_o_ultimo_consumo_da_chamada() -> None:
    # Alguns provedores mandam o acumulado em vários pedaços.
    partial = {"prompt_tokens": 312}
    usage = {"prompt_tokens": 312, "opencode": {"allowance": 0.5}}
    provider = FakeProvider(
        f"data: {json.dumps({'usage': partial})}\n\n"
        + chunk(content="oi")
        + chunk("stop")
        + f"data: {json.dumps({'usage': usage})}\n\n"
    )
    seen: list[dict[str, Any]] = []
    llm = replace(provider.llm, on_usage=seen.append)

    assert [part async for part in llm.stream("conversa-1", [])] == ["oi"]
    assert seen == [usage]


async def test_junta_tool_calls_fragmentadas_e_em_paralelo() -> None:
    provider = FakeProvider(
        chunk(tool_calls=[call_part(0, "", "a")])
        + chunk(tool_calls=[call_part(0, '{"query":')])
        + chunk(tool_calls=[call_part(1, '{"query":"My', "b")])
        + chunk(tool_calls=[call_part(0, '"Hornet"}'), call_part(1, 'la"}')])
        + chunk("tool_calls")
    )

    assert await complete(provider) == [
        ToolCall("a", "search_lore", '{"query":"Hornet"}'),
        ToolCall("b", "search_lore", '{"query":"Myla"}'),
    ]


@pytest.mark.parametrize("status", [402, 429])
async def test_limite_de_uso(status: int) -> None:
    with pytest.raises(LlmLimitError):
        await complete(FakeProvider(httpx.Response(status, text="limite")))


async def test_limite_informa_quanto_esperar() -> None:
    limited = httpx.Response(429, headers={"Retry-After": "7"}, text="limite")

    with pytest.raises(LlmLimitError) as exc:
        await complete(FakeProvider(limited))

    assert exc.value.retry_after == "7"


@pytest.mark.parametrize(
    "code", ["429", '"429"', "402", '"402"', '"rate_limit_exceeded"', '"insufficient_quota"']
)
async def test_limite_avisado_dentro_do_stream(code: str) -> None:
    with pytest.raises(LlmLimitError):
        await complete(FakeProvider(f'data: {{"error": {{"code": {code}}}}}\n\n'))


class Dripping(httpx.AsyncByteStream):
    """Nunca termina, mas manda dados sempre: o timeout de leitura não dispara."""

    closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        while True:
            await asyncio.sleep(0.005)
            yield chunk(reasoning_content="hum").encode()

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.parametrize("status", [200, 500])
async def test_prazo_total_da_chamada(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    monkeypatch.setattr(llm, "TOTAL_TIMEOUT_S", 0.05)
    stream = Dripping()

    async with asyncio.timeout(2):
        with pytest.raises(LlmError, match="TimeoutError"):
            await complete(FakeProvider(httpx.Response(status, stream=stream)))

    assert stream.closed


async def test_cancelar_continua_sendo_cancelamento() -> None:
    stream = Dripping()
    task = asyncio.create_task(complete(FakeProvider(httpx.Response(200, stream=stream))))
    await asyncio.sleep(0.03)

    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert stream.closed


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(500, text="falhou"),
        httpx.Response(302, headers={"location": "https://outro.test"}),
        httpx.ReadTimeout("demorou"),
        chunk(content="cortad"),
        chunk(content="cortad") + chunk("length"),
        "data: {quebrado\n\n",
        'data: {"error": {"message": "falhou"}}\n\n',
    ],
    ids=["500", "redirect", "timeout", "cortado", "length", "json quebrado", "erro no stream"],
)
async def test_outras_falhas(reply: str | httpx.Response | Exception) -> None:
    with pytest.raises(LlmError) as exc:
        await complete(FakeProvider(reply))

    assert not isinstance(exc.value, LlmLimitError)


async def test_erro_nao_mostra_a_chave(caplog: pytest.LogCaptureFixture) -> None:
    echoed = FakeProvider(httpx.Response(401, text=f"chave inválida: {API_KEY}"))
    in_header = FakeProvider(httpx.LocalProtocolError(f"Illegal header value b'{API_KEY}'"))

    for provider in (echoed, in_header):
        with pytest.raises(LlmError) as exc:
            await complete(provider)
        logging.getLogger("teste").error("falhou", exc_info=exc.value)

    assert "401" in caplog.text
    assert API_KEY not in caplog.text
    assert API_KEY not in repr(echoed.llm)
