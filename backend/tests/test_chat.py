import json
from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database import get_session
from app.main import create_app
from app.services.chat import MAX_SEARCH_ROUNDS, Delta, Event, Searching, Sources, answer
from app.services.llm import Llm, LlmError
from tests.llm import API_KEY, FakeProvider, call_part, chunk, says, searches

CONVERSATION = "7b0c5a52-9d0e-4a53-8a3c-0f3f6f1f2a11"
QUESTION = [{"role": "user", "content": "Quem é o Rei Pálido?"}]


async def ask(
    db: AsyncSession, provider: FakeProvider, messages: list[dict[str, str]] = QUESTION
) -> list[Event]:
    return [event async for event in answer(db, provider.llm, CONVERSATION, messages)]


def tool_results(body: dict[str, Any]) -> list[str]:
    return [m["content"] for m in body["messages"] if m["role"] == "tool"]


async def test_busca_responde_e_devolve_so_as_fontes_citadas(lore: AsyncSession) -> None:
    provider = FakeProvider(searches("pale king"), says("É um Wyrm [", "1][99]."))

    *events, sources = await ask(lore, provider)

    assert events == [Searching("pale king"), Delta("É um Wyrm ["), Delta("1][99].")]
    assert isinstance(sources, Sources)
    assert {n: p.page for n, p in sources.cited.items()} == {1: "The Pale King"}
    [result] = tool_results(provider.bodies[1])
    assert "[1] The Pale King | Background\nAn ancient Wyrm who transformed." in result
    assert "[2] Hornet | Background\nShe is the daughter of the Pale King." in result


async def test_trecho_repetido_mantem_o_numero(lore: AsyncSession) -> None:
    provider = FakeProvider(
        searches("wyrm", "myla"), searches("pale king"), says("[3] e [1] e [3]")
    )

    *_, sources = await ask(lore, provider)

    wyrm, myla, pale_king = tool_results(provider.bodies[2])
    assert wyrm.startswith("[1] The Pale King")
    assert myla.startswith("[2] Myla")
    assert pale_king.startswith("[1] The Pale King")
    assert "[3] Hornet" in pale_king
    assert isinstance(sources, Sources)
    assert [(n, p.page) for n, p in sources.cited.items()] == [(1, "The Pale King"), (3, "Hornet")]


async def test_devolve_cada_resultado_para_a_sua_tool_call(lore: AsyncSession) -> None:
    provider = FakeProvider(searches("wyrm", "silksong"), says("ok"))

    await ask(lore, provider)

    call_message, first, second = provider.bodies[1]["messages"][-3:]
    assert [c["id"] for c in call_message["tool_calls"]] == ["call_0", "call_1"]
    assert [first["tool_call_id"], second["tool_call_id"]] == ["call_0", "call_1"]
    assert second["content"] == "No passages found."


async def test_fonte_citada_so_no_rascunho_nao_conta(lore: AsyncSession) -> None:
    draft = chunk(content="Rascunho [1]") + searches("myla")
    provider = FakeProvider(searches("wyrm"), draft, says("Final [2]"))

    *_, sources = await ask(lore, provider)

    assert isinstance(sources, Sources)
    assert [p.page for p in sources.cited.values()] == ["Myla"]


@pytest.mark.parametrize(
    "arguments", ["", "{", "[]", "{}", '{"query": 1}', '{"query": " "}', '{"query": "\\ud800"}']
)
async def test_argumentos_invalidos_nao_derrubam_a_resposta(
    lore: AsyncSession, arguments: str
) -> None:
    bad_call = chunk(tool_calls=[call_part(0, arguments, "a")]) + chunk("tool_calls")
    provider = FakeProvider(bad_call, says("Tudo bem"))

    assert await ask(lore, provider) == [Delta("Tudo bem"), Sources({})]
    call_message = provider.bodies[1]["messages"][-2]
    # O provedor pode recusar um histórico com JSON quebrado.
    assert call_message["tool_calls"][0]["function"]["arguments"] == "{}"


async def test_ultima_rodada_forca_resposta_em_texto(lore: AsyncSession) -> None:
    provider = FakeProvider(*[searches("wyrm")] * MAX_SEARCH_ROUNDS, says("Pronto [1]"))

    events = await ask(lore, provider)

    assert events.count(Searching("wyrm")) == MAX_SEARCH_ROUNDS
    *searching, last = provider.bodies
    assert {body["tool_choice"] for body in searching} == {"auto"}
    assert last["tool_choice"] == "none"
    assert last["messages"][-1]["role"] == "system"


@pytest.mark.parametrize(
    "last",
    [searches("wyrm"), says(), says(" \n")],
    ids=["insiste em buscar", "vazia", "só espaços"],
)
async def test_sem_resposta_utilizavel_vira_erro(lore: AsyncSession, last: str) -> None:
    provider = FakeProvider(*[searches("wyrm")] * MAX_SEARCH_ROUNDS, last)

    with pytest.raises(LlmError):
        await ask(lore, provider)


@pytest.mark.parametrize(
    "pieces",
    [["Oi\n<｜DSML｜ calls>"], ["Oi\n<", "｜DS", "ML｜ calls>"], ["Oi\n", "<", "｜DSML｜ calls>"]],
    ids=["inteira", "partida", "sinal sozinho"],
)
async def test_busca_escrita_como_texto_nao_chega_ao_cliente(
    lore: AsyncSession, pieces: list[str]
) -> None:
    provider = FakeProvider(says(*pieces))
    received = ""

    with pytest.raises(LlmError):
        async for event in answer(lore, provider.llm, CONVERSATION, QUESTION):
            assert isinstance(event, Delta)
            received += event.text

    assert "<" not in received
    assert "DS" not in received


async def test_sinal_de_menor_comum_chega_inteiro(lore: AsyncSession) -> None:
    *deltas, _ = await ask(lore, FakeProvider(says("a <", " b <", "< c", " <")))

    assert "".join(d.text for d in deltas if isinstance(d, Delta)) == "a < b << c <"


async def test_rascunho_so_com_busca_invalida_vira_erro(lore: AsyncSession) -> None:
    bad_call = chunk(content="Vou buscar") + chunk(tool_calls=[call_part(0, "{", "a")])

    with pytest.raises(LlmError):
        await ask(lore, FakeProvider(bad_call + chunk("tool_calls"), says("Resposta")))


async def test_fontes_citadas_no_mesmo_colchete(lore: AsyncSession) -> None:
    *_, sources = await ask(lore, FakeProvider(searches("pale king"), says("Fato [1, 2][7,8]")))

    assert isinstance(sources, Sources)
    assert list(sources.cited) == [1, 2]


async def test_resposta_antiga_so_com_marcadores_nao_vai_vazia(lore: AsyncSession) -> None:
    provider = FakeProvider(says("ok"))

    await ask(lore, provider, [*QUESTION, {"role": "assistant", "content": "[1]"}, *QUESTION])

    assert provider.bodies[0]["messages"][2]["content"].strip()


async def test_tira_marcadores_so_das_respostas_antigas(lore: AsyncSession) -> None:
    provider = FakeProvider(says("ok"))
    history = [
        {"role": "user", "content": "E o item [1]?"},
        {"role": "assistant", "content": "É o rei [1][3]. Fim [2, 4]."},
        {"role": "user", "content": "E a filha dele?"},
    ]

    await ask(lore, provider, history)

    system, *sent = provider.bodies[0]["messages"]
    assert system["role"] == "system"
    assert [m["content"] for m in sent] == ["E o item [1]?", "É o rei. Fim.", "E a filha dele?"]


async def test_parar_de_ler_fecha_a_conexao_com_o_provedor(lore: AsyncSession) -> None:
    class Endless(httpx.AsyncByteStream):
        closed = False

        async def __aiter__(self) -> AsyncIterator[bytes]:
            while True:
                yield chunk(content="a").encode()

        async def aclose(self) -> None:
            self.closed = True

    stream = Endless()
    provider = FakeProvider(httpx.Response(200, stream=stream))

    async with aclosing(answer(lore, provider.llm, CONVERSATION, QUESTION)) as events:
        assert await anext(events) == Delta("a")

    assert stream.closed
    assert len(provider.requests) == 1


# Rota


def app_with(url: str, llm: Llm | None, db: AsyncSession | None = None) -> FastAPI:
    app = create_app(Settings(_env_file=None, database_url=url, redis_addr="127.0.0.1:1"))
    app.state.llm = llm
    if db:
        app.dependency_overrides[get_session] = lambda: db
    return app


async def post(app: FastAPI, body: Any) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        if isinstance(body, str):
            return await client.post(
                "/api/chat", content=body, headers={"Content-Type": "application/json"}
            )
        return await client.post("/api/chat", json=body)


def body(messages: Any = QUESTION, conversation_id: str = CONVERSATION) -> dict[str, Any]:
    return {"conversation_id": conversation_id, "messages": messages}


def events_of(response: httpx.Response) -> list[tuple[str, Any]]:
    events = []
    for block in response.text.strip().split("\n\n"):
        event, data = block.split("\n")
        events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


async def test_post_chat_no_formato_do_contrato(lore: AsyncSession, test_database_url: str) -> None:
    thinking = chunk(reasoning_content="pensamento")
    provider = FakeProvider(thinking + searches("wyrm"), thinking + says("É um Wyrm.\n\nFim [1]"))

    response = await post(app_with(test_database_url, provider.llm, lore), body())

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "pensamento" not in response.text
    searching, delta, (name, sources), done = events_of(response)
    assert searching == ("searching", {"query": "wyrm"})
    assert delta == ("delta", {"text": "É um Wyrm.\n\nFim [1]"})
    assert name == "sources"
    assert isinstance(sources["sources"][0].pop("id"), int)
    assert sources == {
        "license": {
            "name": "CC BY-SA 3.0",
            "url": "https://creativecommons.org/licenses/by-sa/3.0/",
        },
        "sources": [
            {
                "number": 1,
                "page": "The Pale King",
                "section": "Background",
                "text": "An ancient Wyrm who transformed.",
                "url": "https://hollowknight.wiki/w/X",
                "revision_id": 1,
            }
        ],
    }
    assert done == ("done", {})
    assert provider.requests[0].headers["x-opencode-session"] == CONVERSATION


@pytest.mark.parametrize(
    ("reply", "code"),
    [
        (httpx.Response(429, text="detalhe interno"), "LLM_LIMIT"),
        (httpx.Response(402, text="detalhe interno"), "LLM_LIMIT"),
        (httpx.Response(500, text="detalhe interno"), "LLM_ERROR"),
        (chunk(content="corta"), "LLM_ERROR"),
        (RuntimeError("detalhe interno"), "LLM_ERROR"),
    ],
)
async def test_falha_da_ia_encerra_com_error_sem_done(
    lore: AsyncSession, test_database_url: str, reply: Any, code: str
) -> None:
    response = await post(app_with(test_database_url, FakeProvider(reply).llm, lore), body())

    assert response.status_code == 200
    events = events_of(response)
    name, data = events[-1]
    assert name == "error"
    assert data["error"]["code"] == code
    assert data["error"]["message"]
    assert "done" not in dict(events)
    assert "detalhe interno" not in response.text


async def test_falha_do_banco_no_meio(caplog: pytest.LogCaptureFixture) -> None:
    provider = FakeProvider(searches("wyrm"))

    response = await post(app_with("postgresql+psycopg://u:p@127.0.0.1:1/x", provider.llm), body())

    searching, (name, data) = events_of(response)
    assert searching == ("searching", {"query": "wyrm"})
    assert (name, data["error"]["code"]) == ("error", "LLM_ERROR")
    assert "127.0.0.1" not in response.text
    assert "OperationalError" in caplog.text


def turns(count: int) -> list[dict[str, str]]:
    return [{"role": ("user", "assistant")[i % 2], "content": "oi"} for i in range(count)]


@pytest.mark.parametrize(
    "messages",
    [
        turns(19),
        [{"role": "user", "content": f"  {'a' * 1000}  "}],
        [*turns(1), {"role": "assistant", "content": "a" * 8000}, *turns(1)],
    ],
    ids=["19 mensagens", "user com 1000", "assistant com 8000"],
)
async def test_post_chat_aceita_os_limites(
    lore: AsyncSession, test_database_url: str, messages: Any
) -> None:
    app = app_with(test_database_url, FakeProvider(says("ok")).llm, lore)

    assert (await post(app, body(messages))).status_code == 200


@pytest.mark.parametrize(
    "invalid",
    [
        {"messages": QUESTION},
        {"conversation_id": CONVERSATION},
        body(conversation_id="abc"),
        body([]),
        body(turns(2)),
        body(turns(21)),
        body(turns(2)[1:]),
        body(turns(1) * 3),
        body([{"role": "system", "content": "oi"}]),
        body([{"role": "user"}]),
        body([{"role": "user", "content": "   "}]),
        body([{"role": "user", "content": "a" * 1001}]),
        body([*turns(1), {"role": "assistant", "content": "a" * 8001}, *turns(1)]),
    ],
)
async def test_post_chat_input_invalido(test_database_url: str, invalid: dict[str, Any]) -> None:
    provider = FakeProvider()

    response = await post(app_with(test_database_url, provider.llm), invalid)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert provider.requests == []


async def test_post_chat_json_quebrado(test_database_url: str) -> None:
    response = await post(app_with(test_database_url, FakeProvider().llm), "{")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "BAD_REQUEST"


@pytest.mark.parametrize("env", [{}, {"OPENCODE_API_KEY": API_KEY}, {"LLM_MODEL": "modelo-x"}])
async def test_sem_ia_configurada_a_api_sobe_e_o_chat_devolve_503(
    test_database_url: str, monkeypatch: pytest.MonkeyPatch, env: dict[str, str]
) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    app = create_app(
        Settings(_env_file=None, database_url=test_database_url, redis_addr="127.0.0.1:1")
    )

    async with app.router.lifespan_context(app):
        response = await post(app, body())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


async def test_ia_configurada_pelo_ambiente(
    test_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENCODE_API_KEY", API_KEY)
    monkeypatch.setenv("LLM_MODEL", "modelo-x")
    settings = Settings(_env_file=None, database_url=test_database_url, redis_addr="127.0.0.1:1")
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        assert app.state.llm.api_key.get_secret_value() == API_KEY
        assert app.state.llm.model == "modelo-x"

    assert app.state.llm.http.is_closed
    assert API_KEY not in repr(settings)
