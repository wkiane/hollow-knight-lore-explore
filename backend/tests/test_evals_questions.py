from pathlib import Path

import pytest

from evals.checks import check
from evals.models import Question, Source
from evals.questions import QUESTIONS_FILE, load_questions


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "perguntas.toml"
    path.write_text(text, encoding="utf-8")
    return path


ONE = '[[questions]]\nid = "a"\nquestion = "Quem?"\nexpected = "Alguém"\n'
TWO = ONE + ONE.replace('"a"', '"b"')


def test_perguntas_do_projeto_sao_validas() -> None:
    questions = load_questions(QUESTIONS_FILE)

    assert len(questions) >= 15
    assert any(q.history for q in questions)
    assert any(q.pages == [] for q in questions)


def test_only_filtra_na_ordem_do_arquivo(tmp_path: Path) -> None:
    path = write(tmp_path, TWO)

    assert [q.id for q in load_questions(path, ["b", "a"])] == ["a", "b"]
    assert [q.id for q in load_questions(path, ["b"])] == ["b"]


@pytest.mark.parametrize(
    ("text", "only", "message"),
    [
        (ONE, ["x"], "x"),
        (ONE + ONE, [], "repetido"),
        (ONE + 'contain = ["erro de digitação"]\n', [], "contain"),
        ("[[questions]\n", [], "TOML"),
        ("", [], "questions"),
    ],
    ids=["id desconhecido", "id repetido", "campo desconhecido", "TOML quebrado", "vazio"],
)
def test_arquivo_invalido_explica_o_erro(
    tmp_path: Path, text: str, only: list[str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        load_questions(write(tmp_path, text), only)


HORNET = Source(number=1, page="Hornet", section="Background", text="...")


def failed(answer: str, sources: list[Source] | None = None, **fields: object) -> set[str]:
    question = Question.model_validate(
        {"id": "a", "question": "Quem?", "expected": "x", "pages": ["Hornet"], **fields}
    )
    checks = check(question, answer, [HORNET] if sources is None else sources)
    return {c.name for c in checks if not c.ok}


def test_resposta_boa_passa_em_tudo() -> None:
    answer = "Hornet é filha do Rei Pálido (Pale King) [1].\n\nEla protege Hallownest [1]."

    assert failed(answer, contains=["rei palido|pale king"], excludes=["Radiância"]) == set()


def test_fontes_e_paginas() -> None:
    other = HORNET.model_copy(update={"page": "Myla"})

    assert failed("Oi", []) == {"citou fontes", "página esperada"}
    assert failed("Oi [1]", [other]) == {"página esperada"}
    assert failed("Oi [1]", pages=[]) == {"não citou fontes"}
    assert failed("Oi", [], pages=None) == set()


def test_termos_ignoram_acento_e_caixa_e_comecam_em_palavra() -> None:
    assert failed("A INFECÇÃO", contains=["infecc|praga"]) == set()
    assert failed("Nada", contains=["infecc|praga", "nada"]) == {"termos esperados"}
    assert failed("Leva Açúcar", excludes=["acucar"]) == {"termos proibidos"}
    assert failed("uma desova", excludes=["ova"]) == set()


@pytest.mark.parametrize(
    "answer",
    ["**Hornet**", "# Hornet", "- item", "1. item", "`x`", "[a](https://x.y)", "|a|b|", "*oi*"],
)
def test_markdown(answer: str) -> None:
    assert failed(answer) == {"sem Markdown"}


@pytest.mark.parametrize("answer", ["Ele disse - e saiu [1][2].", "2 * 3 * 4", "Em 2017. Fim"])
def test_texto_comum_nao_e_markdown(answer: str) -> None:
    assert failed(answer) == set()


def test_ate_tres_paragrafos() -> None:
    assert failed("a\n\nb\n \nc\n") == set()
    assert failed("a\n\nb\n\nc\n\nd") == {"até 3 parágrafos"}


@pytest.mark.parametrize(
    ("answer", "ok"),
    [
        ("A Hornet (Hornet) luta", False),
        ("o Troupe Master Grimm (troupe master grimm)", False),
        ("o Vazio (Void)", True),
        ("Senhor (or)", True),
        ("(Hornet) luta", True),
    ],
)
def test_nome_repetido_entre_parenteses(answer: str, ok: bool) -> None:
    assert (failed(answer) == set()) is ok
