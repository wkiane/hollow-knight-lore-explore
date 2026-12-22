import json
from typing import Any

import httpx
import pytest

from app.services.llm import LlmLimitError
from evals.judge import judge
from evals.models import PastTurn, Question, Result, Source
from tests.llm import FakeProvider, says

QUESTION = Question(
    id="a",
    question="E a filha dele?",
    expected="Hornet",
    history=[PastTurn(question="Quem é o Rei?", answer="Um Wyrm.")],
)
RESULT = Result(
    model="modelo-secreto",
    question_id="a",
    repeat=1,
    answer="Hornet é a filha\ndo Rei Pálido [1]. Ela gosta de chá.",
    sources=[Source(number=1, page="Hornet", section="Background", text="Daughter of the King.")],
)
REPLY: dict[str, Any] = {
    "fidelity": 4,
    "unsupported": [{"quote": "Ela gosta de chá", "problem": "não está no trecho"}],
    "language": 5,
    "language_errors": [],
    "solved": "sim",
}


def reply(**changes: object) -> str:
    return says(json.dumps(REPLY | changes, ensure_ascii=False))


async def test_juiz_recebe_os_trechos_e_nao_sabe_o_modelo() -> None:
    provider = FakeProvider(reply())

    verdict, error = await judge(provider.llm, QUESTION, RESULT)

    assert error is None
    assert verdict is not None
    assert (verdict.fidelity, verdict.language, verdict.solved) == (4, 5, "sim")
    assert verdict.unsupported[0].quote == "Ela gosta de chá"
    [body] = provider.bodies
    sent = json.loads(body["messages"][-1]["content"])
    assert sent["pergunta"] == QUESTION.question
    assert sent["resposta"] == RESULT.answer
    assert sent["trechos_citados"] == [
        {"numero": 1, "pagina": "Hornet", "secao": "Background", "texto": "Daughter of the King."}
    ]
    assert "Um Wyrm." in json.dumps(sent, ensure_ascii=False)
    assert "modelo-secreto" not in json.dumps(body)


@pytest.mark.parametrize("indent", [None, 2])
async def test_aceita_json_com_texto_em_volta(indent: int | None) -> None:
    text = json.dumps(REPLY, indent=indent)
    provider = FakeProvider(says(f"Avaliação {{rápida}}:\n```json\n{text}\n```"))

    verdict, _ = await judge(provider.llm, QUESTION, RESULT)

    assert verdict is not None


async def test_descarta_erro_que_nao_esta_na_resposta() -> None:
    errors = [
        {"quote": "a FILHA do rei", "problem": "existe, com outra caixa e quebra de linha"},
        {"quote": "os menina", "problem": "inventado"},
        {"quote": " ", "problem": "vazio"},
    ]
    provider = FakeProvider(reply(language=3, language_errors=errors))

    verdict, _ = await judge(provider.llm, QUESTION, RESULT)

    assert verdict is not None
    assert [e.quote for e in verdict.language_errors] == ["a FILHA do rei"]
    assert verdict.discarded == 2


@pytest.mark.parametrize(
    ("answer", "quote"),
    [
        ("Ela disse “sem custo” e saiu", 'disse "sem custo" e'),
        ('Ela disse "sem custo" e saiu', "disse “sem custo” e"),
        ("O ‘Vazio’ d’água", "'Vazio' d'água"),
        ('Ela disse "sem custo"', "disse 'sem custo'"),
        ("Ela disse «sem custo»", 'disse "sem custo"'),
    ],
)
async def test_aspas_diferentes_nao_descartam_erro_real(answer: str, quote: str) -> None:
    errors = [{"quote": quote, "problem": "x"}]
    provider = FakeProvider(reply(language=4, language_errors=errors, fidelity=5, unsupported=[]))

    verdict, _ = await judge(provider.llm, QUESTION, RESULT.model_copy(update={"answer": answer}))

    assert verdict is not None
    assert verdict.discarded == 0


INVENTED = [{"quote": "não está na resposta", "problem": "x"}]
REAL = [{"quote": "gosta de chá", "problem": "x"}]
MISMATCHED = {
    "idioma baixo só com erro inventado": reply(language=2, language_errors=INVENTED),
    "fidelidade baixa só com erro inventado": reply(fidelity=2, unsupported=INVENTED),
    "idioma baixo sem lista": reply(language=4),
    "idioma 5 com erro": reply(language_errors=REAL),
    "fidelidade 5 com erro": reply(fidelity=5),
}


@pytest.mark.parametrize("mismatched", MISMATCHED.values(), ids=MISMATCHED.keys())
async def test_nota_que_nao_combina_com_a_lista_e_formato_invalido(mismatched: str) -> None:
    provider = FakeProvider(mismatched, reply())
    verdict, error = await judge(provider.llm, QUESTION, RESULT)

    assert verdict is not None
    assert verdict.fidelity == 4
    assert error is None

    verdict, error = await judge(FakeProvider(mismatched, mismatched).llm, QUESTION, RESULT)

    assert verdict is None
    assert error is not None
    assert "não combina" in error


async def test_nota_5_com_erro_inventado_vale() -> None:
    provider = FakeProvider(reply(language_errors=INVENTED))

    verdict, _ = await judge(provider.llm, QUESTION, RESULT)

    assert verdict is not None
    assert (verdict.language, verdict.language_errors, verdict.discarded) == (5, [], 1)


BROKEN = {
    "sem JSON": says("Nota 5!"),
    "cortado": says('{"fidelity": 5'),
    "nota fora da escala": reply(fidelity=6),
    "campo faltando": says('{"fidelity": 5}'),
    "falha do provedor": httpx.Response(500, text="falhou"),
}


@pytest.mark.parametrize("broken", BROKEN.values(), ids=BROKEN.keys())
async def test_formato_quebrado_tenta_de_novo_uma_vez(broken: str | httpx.Response) -> None:
    provider = FakeProvider(broken, reply())

    verdict, error = await judge(provider.llm, QUESTION, RESULT)

    assert verdict is not None
    assert error is None


async def test_formato_quebrado_duas_vezes_fica_sem_nota() -> None:
    provider = FakeProvider(says("Nota 5!"), says("Nota 5!"))

    verdict, error = await judge(provider.llm, QUESTION, RESULT)

    assert verdict is None
    assert error
    assert len(provider.requests) == 2


async def test_limite_no_juiz_nao_vira_sem_nota() -> None:
    provider = FakeProvider(httpx.Response(429, text="limite"))

    with pytest.raises(LlmLimitError):
        await judge(provider.llm, QUESTION, RESULT)
