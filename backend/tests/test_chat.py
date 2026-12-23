import asyncio
import json
from collections.abc import AsyncIterator, MutableMapping, Sequence
from contextlib import aclosing
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.config import Settings
from app.database import get_session
from app.main import create_app
from app.models import Conversation, Turn
from app.routes.chat import get_previous_turns, limit_questions
from app.services.chat import MAX_SEARCH_ROUNDS, Delta, Event, Searching, Sources, answer
from app.services.conversations import delete_conversation, get_conversation, save_turn
from app.services.llm import Llm, LlmError
from tests.db import wait_blocked
from tests.llm import API_KEY, FakeProvider, call_part, chunk, says, searches, uses

CONVERSATION = UUID("7b0c5a52-9d0e-4a53-8a3c-0f3f6f1f2a11")
TURN = UUID("0d3c1f0e-6a55-4c0b-9f43-5a1b7f1f2a22")
QUESTION = "Quem é o Rei Pálido?"


async def ask(
    db: AsyncSession, provider: FakeProvider, turns: Sequence[Turn] = (), question: str = QUESTION
) -> list[Event]:
    return [event async for event in answer(db, provider.llm, CONVERSATION, turns, question)]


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


async def test_prompt_leva_o_glossario_em_portugues(lore: AsyncSession) -> None:
    provider = FakeProvider(says("ok"))

    await ask(lore, provider)

    prompt = provider.bodies[0]["messages"][0]["content"]
    _, glossary = prompt.split("Portuguese glossary")
    for entry in (
        "Pale King = Rei Pálido",
        "Deepnest = Ninho Profundo",
        "Nail = Ferrão;",
        "Needle = Agulha;",
        "Lightseeds = Sementes de Luz",
    ):
        assert entry in glossary
    assert "Void Heart =" not in glossary
    kept = next(line for line in glossary.splitlines() if line.startswith("Always in English"))
    assert "Dirtmouth" in kept
    assert "Hollow Knight" in kept
    assert "Void Heart" in kept
    assert "Stag Station" in kept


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
    assert sources.answer == "Final [2]"


@pytest.mark.parametrize(
    "arguments", ["", "{", "[]", "{}", '{"query": 1}', '{"query": " "}', '{"query": "\\ud800"}']
)
async def test_argumentos_invalidos_nao_derrubam_a_resposta(
    lore: AsyncSession, arguments: str
) -> None:
    bad_call = chunk(tool_calls=[call_part(0, arguments, "a")]) + chunk("tool_calls")
    provider = FakeProvider(bad_call, says("Tudo bem"))

    assert await ask(lore, provider) == [Delta("Tudo bem"), Sources({}, "Tudo bem")]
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
        async for event in answer(lore, provider.llm, CONVERSATION, [], QUESTION):
            assert isinstance(event, Delta)
            received += event.text

    assert "<" not in received
    assert "DS" not in received


async def test_sinal_de_menor_comum_chega_inteiro(lore: AsyncSession) -> None:
    *deltas, sources = await ask(lore, FakeProvider(says("a <", " b <", "< c", " <")))

    assert "".join(d.text for d in deltas if isinstance(d, Delta)) == "a < b << c <"
    assert isinstance(sources, Sources)
    assert sources.answer == "a < b << c <"


@pytest.mark.parametrize("size", [1, 2, 3, 7, 1000])
@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("Os pais da Hornet (Hornet) são dois.", "Os pais da Hornet são dois."),
        ("A Hornet (Hornet), filha", "A Hornet, filha"),
        ("É a Hornet (Hornet).", "É a Hornet."),
        ("É a Hornet (Hornet)", "É a Hornet"),
        ("o Hollow Knight  (hollow knight) caiu", "o Hollow Knight caiu"),
        ("a “Hornet” [1] (“Hornet”) luta", "a “Hornet” [1] luta"),
        ("a Hornet (Hornet [1][2]) luta", "a Hornet [1][2] luta"),
        ("Mas Hornet (Hornet) o enfrenta.", "Mas Hornet o enfrenta."),
        ("Ele caiu. Quando Hornet (Hornet) chega", "Ele caiu. Quando Hornet chega"),
        ("Fim\n\nPorém Quirrel (Quirrel) sai", "Fim\n\nPorém Quirrel sai"),
        ("Caiu. [1] Mas Hornet (Hornet) luta", "Caiu. [1] Mas Hornet luta"),
        ("Caiu [1]. Mas Hornet (Hornet) luta", "Caiu [1]. Mas Hornet luta"),
        ("Diz: “Mas Hornet (Hornet) luta”", "Diz: “Mas Hornet luta”"),
        ("Ele “caiu!” Mas Hornet (Hornet) luta", "Ele “caiu!” Mas Hornet luta"),
        *[
            (text, text)
            for text in (
                "o Rei Pálido (Pale King) é",
                "um Mosskin (povo do musgo) é",
                "o Troupe Master Grimm (Grimm) é",
                "O Troupe Master Grimm (Grimm) é",
                "Troupe Master Grimm (Grimm) é",
                "Caiu. [1] Troupe Master Grimm (Grimm) é",
                "Hornet\n(Hornet) é",
                "Senhor (or) é",
                "a Hornet () é",
                "a Hornet (Hornet é forte.\n\nFim",
                "a Hornet (Hornet",
                "a Hornet (",
                "a Hornet (Hornet <",
                "a < b  (c < d) \n fim ",
                f"a Hornet ({'x' * 100}) é",
            )
        ],
    ],
)
async def test_tira_parentese_que_repete_o_nome(
    lore: AsyncSession, written: str, expected: str, size: int
) -> None:
    pieces = [written[i : i + size] for i in range(0, len(written), size)]

    *deltas, sources = await ask(lore, FakeProvider(says(*pieces)))

    assert "".join(d.text for d in deltas if isinstance(d, Delta)) == expected
    assert sources == Sources({}, expected)


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("Hornet (Hornet) Quirrel (Quirrel).", "Hornet Quirrel."),
        ("a Hornet (Hornet) Quirrel (Quirrel).", "a Hornet Quirrel (Quirrel)."),
        ("a Hornet (Hornet) (Hornet) luta", "a Hornet luta"),
        ("a Hornet (Hornet [1]) (Hornet) luta", "a Hornet [1] luta"),
    ],
)
async def test_parenteses_proximos_nao_dependem_do_corte(
    lore: AsyncSession, written: str, expected: str
) -> None:
    for cut in range(len(written)):
        pieces = [piece for piece in (written[:cut], written[cut:]) if piece]

        *deltas, sources = await ask(lore, FakeProvider(says(*pieces)))

        assert "".join(d.text for d in deltas if isinstance(d, Delta)) == expected, pieces
        assert sources == Sources({}, expected), pieces


async def test_texto_retido_sai_quando_a_rodada_termina(lore: AsyncSession) -> None:
    draft = chunk(content="Rascunho (Hor") + searches("wyrm")
    provider = FakeProvider(*[draft] * MAX_SEARCH_ROUNDS, says("Fim (Hor"))

    events = await ask(lore, provider)

    round_events = [Delta("Rascunho"), Delta(" (Hor"), Searching("wyrm")]
    end = [Delta("Fim"), Delta(" (Hor"), Sources({}, "Fim (Hor")]
    assert events == round_events * MAX_SEARCH_ROUNDS + end


async def test_parentese_que_nao_fecha_nao_trava_a_transmissao(lore: AsyncSession) -> None:
    written = "a Hornet (" + "x" * 500

    *deltas, _ = await ask(lore, FakeProvider(says(*written)))

    # Só o começo do parêntese fica retido; o resto sai pedaço a pedaço.
    assert len(deltas) > 400
    assert max(len(d.text) for d in deltas if isinstance(d, Delta)) < 50


@pytest.mark.parametrize("size", [1, 2, 1000])
async def test_marcacao_dentro_de_parentese_nao_chega_ao_cliente(
    lore: AsyncSession, size: int
) -> None:
    written = "Oi (Hornet <｜DSML｜ calls>"
    provider = FakeProvider(says(*[written[i : i + size] for i in range(0, len(written), size)]))
    received = ""

    with pytest.raises(LlmError):
        async for event in answer(lore, provider.llm, CONVERSATION, [], QUESTION):
            assert isinstance(event, Delta)
            received += event.text

    assert "<" not in received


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

    await ask(lore, provider, [Turn(question="Quem?", answer="[1]")])

    assert provider.bodies[0]["messages"][2]["content"].strip()


async def test_tira_marcadores_so_das_respostas_antigas(lore: AsyncSession) -> None:
    provider = FakeProvider(says("ok"))
    turn = Turn(question="E o item [1]?", answer="É o rei [1][3]. Fim [2, 4].")

    await ask(lore, provider, [turn], "E a filha dele?")

    system, *sent = provider.bodies[0]["messages"]
    assert system["role"] == "system"
    assert sent == [
        {"role": "user", "content": "E o item [1]?"},
        {"role": "assistant", "content": "É o rei. Fim."},
        {"role": "user", "content": "E a filha dele?"},
    ]


async def test_corta_resposta_antiga_em_8000_caracteres(lore: AsyncSession) -> None:
    provider = FakeProvider(says("ok"))

    await ask(lore, provider, [Turn(question="Quem?", answer="a" * 8001)])

    assert provider.bodies[0]["messages"][2]["content"] == "a" * 8000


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

    async with aclosing(answer(lore, provider.llm, CONVERSATION, [], QUESTION)) as events:
        assert await anext(events) == Delta("a")

    assert stream.closed
    assert len(provider.requests) == 1


async def usage_of(db: AsyncSession, *replies: str) -> Any:
    *_, sources = await ask(db, FakeProvider(*replies))
    assert isinstance(sources, Sources)
    return sources.usage


async def test_consumo_soma_buscas_rascunho_e_resposta(lore: AsyncSession) -> None:
    usage = await usage_of(
        lore,
        uses(1000, 20) + searches("wyrm"),
        uses(2000, 30) + chunk(content="Rascunho") + searches("myla"),
        uses(3000, 0) + says("Fim"),
    )

    assert usage == {"input_tokens": 6000, "output_tokens": 50}


@pytest.mark.parametrize("missing", [0, 1], ids=["na busca", "na resposta"])
async def test_uma_chamada_sem_consumo_anula_a_soma(lore: AsyncSession, missing: int) -> None:
    replies = [searches("wyrm"), says("Fim")]
    replies[1 - missing] = uses(1000, 20) + replies[1 - missing]

    assert await usage_of(lore, *replies) is None


@pytest.mark.parametrize(
    "usage",
    [
        "null",
        "[]",
        "{}",
        "7",
        '"muito"',
        "[1, 2]",
        '{"prompt_tokens": 5}',
        *[
            f'{{"prompt_tokens": 5, "completion_tokens": {value}}}'
            for value in ("null", "-1", "1.5", '"12"', "true", "[]", "{}", "Infinity")
        ],
    ],
)
async def test_consumo_invalido_nao_derruba_a_resposta(lore: AsyncSession, usage: str) -> None:
    provider = FakeProvider(
        uses(1000, 20) + searches("wyrm"), f'data: {{"usage": {usage}}}\n\n' + says("Fim")
    )

    assert (await ask(lore, provider))[1:] == [Delta("Fim"), Sources({}, "Fim", None)]


async def test_consumo_bruto_continua_chegando_a_quem_o_pediu(lore: AsyncSession) -> None:
    provider = FakeProvider(uses(1000, 20) + searches("wyrm"), uses(None, "x") + says("Fim"))
    seen: list[dict[str, Any]] = []
    llm = replace(provider.llm, on_usage=seen.append)

    *_, sources = [event async for event in answer(lore, llm, CONVERSATION, [], QUESTION)]

    assert sources == Sources({}, "Fim", None)
    assert seen == [
        {"prompt_tokens": 1000, "completion_tokens": 20},
        {"prompt_tokens": None, "completion_tokens": "x"},
    ]


def simultaneous_llm() -> Llm:
    """Um Llm para duas perguntas, "1" e "2": cada rodada só sai com as duas à espera."""
    barrier = asyncio.Barrier(2)

    async def reply(request: httpx.Request) -> httpx.Response:
        messages = json.loads(request.content)["messages"]
        question = next(int(m["content"]) for m in messages if m["role"] == "user")
        await barrier.wait()
        # Busca inválida: não passa pelo banco, que aqui é uma sessão só.
        bad_call = chunk(tool_calls=[call_part(0, "{", "a")]) + chunk("tool_calls")
        last = says("ok") if messages[-1]["role"] == "tool" else bad_call
        return httpx.Response(200, text=uses(question * 100, question) + last)

    http = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    return Llm(http, SecretStr(API_KEY), "modelo-x")


async def test_perguntas_simultaneas_nao_misturam_o_consumo(db: AsyncSession) -> None:
    llm = simultaneous_llm()

    async def one(question: str) -> Event:
        return [event async for event in answer(db, llm, uuid4(), [], question)][-1]

    async with asyncio.timeout(5):
        first, second = await asyncio.gather(one("1"), one("2"))

    assert first == Sources({}, "ok", {"input_tokens": 200, "output_tokens": 2})
    assert second == Sources({}, "ok", {"input_tokens": 400, "output_tokens": 4})


# Rota


def app_with(url: str, llm: Llm | None, db: AsyncSession | None = None) -> FastAPI:
    app = create_app(Settings(_env_file=None, database_url=url, redis_addr="127.0.0.1:1"))
    app.state.llm = llm
    app.dependency_overrides[limit_questions] = lambda: None  # testado em test_rate_limit.py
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


def body(**changes: Any) -> dict[str, Any]:
    valid = {"conversation_id": str(CONVERSATION), "turn_id": str(TURN), "question": QUESTION}
    return valid | changes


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
    assert done == ("done", {"usage": None})
    assert provider.requests[0].headers["x-opencode-session"] == str(CONVERSATION)


async def test_done_so_vem_com_o_turno_salvo(lore: AsyncSession, test_database_url: str) -> None:
    provider = FakeProvider(chunk(content="Rascunho") + searches("wyrm"), says("Um ", "Wyrm [1]"))

    response = await post(app_with(test_database_url, provider.llm, lore), body())

    events = events_of(response)
    assert events[-1] == ("done", {"usage": None})
    found = await get_conversation(lore, CONVERSATION)
    assert found
    conversation, [turn] = found
    assert conversation.title == QUESTION
    assert (turn.id, turn.question, turn.answer) == (TURN, QUESTION, "Um Wyrm [1]")
    assert turn.sources == dict(events)["sources"]["sources"]


async def test_continuar_usa_o_historico_salvo_e_repetir_substitui(
    lore: AsyncSession, test_database_url: str
) -> None:
    provider = FakeProvider(says("Um Wyrm [1]."), says("velha"), says("nova"))
    app = app_with(test_database_url, provider.llm, lore)
    second = body(turn_id=str(uuid4()), question="E a filha?")

    for request in (body(), second, second):
        assert events_of(await post(app, request))[-1] == ("done", {"usage": None})

    context = [
        {"role": "user", "content": QUESTION},
        {"role": "assistant", "content": "Um Wyrm."},
        {"role": "user", "content": "E a filha?"},
    ]
    assert [sent["messages"][1:] for sent in provider.bodies[1:]] == [context, context]
    found = await get_conversation(lore, CONVERSATION)
    assert found
    assert [turn.answer for turn in found[1]] == ["Um Wyrm [1].", "nova"]


async def saved_usage(app: FastAPI, conversation_id: UUID = CONVERSATION) -> list[Any]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(f"/api/conversations/{conversation_id}")
    return [turn["usage"] for turn in response.json()["turns"]]


async def test_done_traz_o_consumo_salvo_e_repetir_substitui(
    lore: AsyncSession, test_database_url: str
) -> None:
    provider = FakeProvider(
        uses(1000, 20) + searches("wyrm"),
        uses(2000, 30) + says("Um Wyrm [1]"),
        uses(500, 5) + says("nova"),
        # Uma chamada sem consumo e uma com consumo inválido.
        searches("wyrm"),
        uses(2000, 30) + says("sem consumo"),
        uses(1000, 20) + searches("wyrm"),
        uses("2000", -1) + says("inválido"),
    )
    app = app_with(test_database_url, provider.llm, lore)

    for usage in (
        {"input_tokens": 3000, "output_tokens": 50},
        {"input_tokens": 500, "output_tokens": 5},
        None,
        None,
    ):
        assert events_of(await post(app, body()))[-1] == ("done", {"usage": usage})
        lore.expire_all()
        assert await saved_usage(app) == [usage]


async def test_pedidos_simultaneos_nao_misturam_o_consumo(
    test_database_url: str, engine: AsyncEngine, conversation_id: UUID
) -> None:
    app = app_with(test_database_url, simultaneous_llm())
    # Já existe: os dois pedidos salvam na mesma conversa.
    async with AsyncSession(engine) as db:
        db.add(Conversation(id=conversation_id, title="t"))
        await db.commit()

    async def one(question: str) -> Any:
        request = body(
            conversation_id=str(conversation_id), turn_id=str(uuid4()), question=question
        )
        return events_of(await post(app, request))[-1][1]["usage"]

    async with app.router.lifespan_context(app), asyncio.timeout(5):
        first, second = await asyncio.gather(one("1"), one("2"))
        saved = await saved_usage(app, conversation_id)

    assert first == {"input_tokens": 200, "output_tokens": 2}
    assert second == {"input_tokens": 400, "output_tokens": 4}
    assert sorted(saved, key=lambda usage: usage["input_tokens"]) == [first, second]


async def test_turno_de_outra_conversa_devolve_409(
    lore: AsyncSession, test_database_url: str
) -> None:
    await save_turn(lore, uuid4(), TURN, "Quem?", "Ele.", [], None)
    provider = FakeProvider()

    response = await post(app_with(test_database_url, provider.llm, lore), body())

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["message"] not in ("", "Conflict")
    assert provider.requests == []


async def test_falha_ao_salvar_vira_error_sem_done(
    lore: AsyncSession, test_database_url: str
) -> None:
    await save_turn(lore, uuid4(), TURN, "Quem?", "Ele.", [], None)
    app = app_with(test_database_url, FakeProvider(says("ok")).llm, lore)
    # Como se o conflito surgisse depois da checagem inicial.
    app.dependency_overrides[get_previous_turns] = lambda: (None, [])

    events = events_of(await post(app, body()))

    assert [name for name, _ in events] == ["delta", "sources", "error"]
    assert events[-1][1]["error"]["code"] == "LLM_ERROR"
    assert await get_conversation(lore, CONVERSATION) is None


async def test_conversa_apagada_durante_a_resposta_nao_volta(
    lore: AsyncSession, test_database_url: str
) -> None:
    # Repetir o único turno: não há contexto, mas a conversa já existia.
    await save_turn(lore, CONVERSATION, TURN, "Quem?", "Ele.", [], None)

    async def reply(_: httpx.Request) -> httpx.Response:
        assert await delete_conversation(lore, CONVERSATION)
        return httpx.Response(200, text=says("ok"))

    http = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    app = app_with(test_database_url, Llm(http, SecretStr(API_KEY), "modelo-x"), lore)

    events = events_of(await post(app, body()))

    assert [name for name, _ in events] == ["delta", "sources", "error"]
    assert events[-1][1]["error"]["code"] == "LLM_ERROR"
    assert await get_conversation(lore, CONVERSATION) is None


async def post_until_gone(
    app: FastAPI, body: dict[str, Any], gone: asyncio.Event, last_seen: bytes | None = None
) -> None:
    """Cliente que cai quando `gone` é marcado ou logo depois de receber `last_seen`."""
    request = [{"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}]

    async def receive() -> dict[str, Any]:
        if request:
            return request.pop()
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message: MutableMapping[str, Any]) -> None:
        if last_seen and last_seen in message.get("body", b""):
            gone.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/chat",
        "raw_path": b"/api/chat",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"test"), (b"content-type", b"application/json")],
    }
    async with asyncio.timeout(5):
        await app(scope, receive, send)


async def test_desconectar_no_meio_nao_salva(lore: AsyncSession, test_database_url: str) -> None:
    gone = asyncio.Event()

    async def endless() -> AsyncIterator[bytes]:
        yield chunk(content="parcial").encode()
        await gone.wait()
        # Se ninguém cancelar, a resposta termina bem e seria salva.
        await asyncio.sleep(0.2)
        yield says("fim").encode()

    provider = FakeProvider(httpx.Response(200, content=endless()))

    await post_until_gone(
        app_with(test_database_url, provider.llm, lore), body(), gone, last_seen=b"parcial"
    )

    assert gone.is_set()
    assert await get_conversation(lore, CONVERSATION) is None


async def test_desconectar_enquanto_salva_nao_salva(
    test_database_url: str, engine: AsyncEngine, conversation_id: UUID
) -> None:
    first, gone = uuid4(), asyncio.Event()
    app = app_with(test_database_url, FakeProvider(says("ok")).llm)
    request = body(conversation_id=str(conversation_id), turn_id=str(uuid4()))
    async with AsyncSession(engine) as db:
        await save_turn(db, conversation_id, first, "Quem?", "Ele.", [], None)

    async with app.router.lifespan_context(app), AsyncSession(engine) as blocker:
        await blocker.get(Conversation, conversation_id, with_for_update=True)
        client = asyncio.create_task(post_until_gone(app, request, gone))
        await wait_blocked(engine, blocker)
        gone.set()
        await client

    async with AsyncSession(engine) as db:
        found = await get_conversation(db, conversation_id)
    assert found
    assert [turn.id for turn in found[1]] == [first]


async def test_nao_segura_conexao_do_banco_enquanto_a_ia_escreve(
    test_database_url: str, conversation_id: UUID
) -> None:
    in_use: list[int] = []

    def reply(_: httpx.Request) -> httpx.Response:
        in_use.append(app.state.engine.pool.checkedout())
        return httpx.Response(200, text=searches("wyrm") if len(in_use) == 1 else says("ok"))

    http = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    app = app_with(test_database_url, Llm(http, SecretStr(API_KEY), "modelo-x"))

    async with app.router.lifespan_context(app):
        request = body(conversation_id=str(conversation_id), turn_id=str(uuid4()))
        assert events_of(await post(app, request))[-1] == ("done", {"usage": None})

    assert in_use == [0, 0]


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
    assert await get_conversation(lore, CONVERSATION) is None


async def test_falha_do_banco_no_meio(caplog: pytest.LogCaptureFixture) -> None:
    app = app_with("postgresql+psycopg://u:p@127.0.0.1:1/x", FakeProvider(searches("wyrm")).llm)
    app.dependency_overrides[get_previous_turns] = lambda: (None, [])

    response = await post(app, body())

    searching, (name, data) = events_of(response)
    assert searching == ("searching", {"query": "wyrm"})
    assert (name, data["error"]["code"]) == ("error", "LLM_ERROR")
    assert "127.0.0.1" not in response.text
    assert "OperationalError" in caplog.text


async def test_banco_fora_do_ar_antes_do_stream() -> None:
    provider = FakeProvider()

    response = await post(app_with("postgresql+psycopg://u:p@127.0.0.1:1/x", provider.llm), body())

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert provider.requests == []


@pytest.mark.parametrize("question", ["a", f"  {'a' * 1000}  "])
async def test_post_chat_aceita_os_limites(
    lore: AsyncSession, test_database_url: str, question: str
) -> None:
    provider = FakeProvider(says("ok"))

    response = await post(app_with(test_database_url, provider.llm, lore), body(question=question))

    assert events_of(response)[-1] == ("done", {"usage": None})
    assert provider.bodies[0]["messages"][-1]["content"] == question.strip()


@pytest.mark.parametrize(
    "invalid",
    [
        {"conversation_id": str(CONVERSATION), "messages": [{"role": "user", "content": "oi"}]},
        body(conversation_id="abc"),
        body(conversation_id=None),
        body(turn_id="abc"),
        body(turn_id=None),
        body(question=None),
        body(question=""),
        body(question="   "),
        body(question="a" * 1001),
        json.dumps(body(question="\ud800")),
    ],
)
async def test_post_chat_input_invalido(test_database_url: str, invalid: Any) -> None:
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
    app.dependency_overrides[limit_questions] = lambda: None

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
