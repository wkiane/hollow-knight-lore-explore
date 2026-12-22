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
    [
        "**Hornet**",
        "# Hornet",
        "- item",
        "1. item",
        "`x`",
        "[a](https://x.y)",
        "|a|b|",
        "*oi*",
        "> fala",
        "a\n\n---\n\nb",
        "1) item",
        "• item",
    ],
)
def test_markdown(answer: str) -> None:
    assert failed(answer) == {"sem Markdown"}


@pytest.mark.parametrize(
    "answer",
    [
        "Ele disse - e saiu [1][2].",
        "2 * 3 * 4",
        "Em 2017. Fim",
        "— Sem custo alto demais — disse o rei [1].",
        "– Sem custo – disse.",
        "[1] confirma isso.",
        "1987) é só um ano",
        "Nível 3 > nível 2",
    ],
)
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
        ('A Hornet ("Hornet") luta', False),
        ("A “Hornet” (Hornet) luta", False),
        ("A Hornet [1] (Hornet) luta", False),
        ("A Hornet [1][2] (“Hornet” [3]) luta", False),
        ('o Vazio [1] ("Void")', True),
        ("Hornet (“”) luta", True),
        ("o Vazio (Void)", True),
        ("Senhor (or)", True),
        ("(Hornet) luta", True),
        ("o Troupe Master Grimm (Grimm)", True),
    ],
)
def test_nome_repetido_entre_parenteses(answer: str, ok: bool) -> None:
    assert (failed(answer) == set()) is ok


# Respostas certas que as checagens já reprovaram: (pergunta, página citada, resposta).
CORRECT = [
    ("premissa-mantis", "Mantis Lords", "Elas são imunes à Infecção [1]."),
    ("premissa-mantis", "Mantis Lords", "Pelo contrário, elas se opuseram à Infecção [1]."),
    ("idade-elderbug", None, "A idade dele é um mistério."),
    ("idade-elderbug", None, "A wiki é omissa sobre a idade dele."),
    (
        "rei-palido",
        "Wyrms",
        "Um antigo Wyrm que assumiu a forma de um inseto e fundou o reino [1].",
    ),
    (
        "rei-palido",
        "Higher Beings",
        "É um ser superior pálido que governava o reino e deu consciência aos insetos [1].",
    ),
    ("pais-hornet", "Spider Tribe", "Ela é filha de Herrah, a Besta, com o Rei Pálido [1]."),
    ("pais-hornet", "Hallownest", "A mãe é Herrah e o pai é o Pale King [1]."),
    ("pais-hornet", "Deepnest", "Herrah, rainha de Deepnest, e o rei pálido de Hallownest [1]."),
    (
        "sonhadores",
        "Lore Tablets (Hollow Knight)",
        "São Lurien, Monomon e Herrah. O sono deles protege o Receptáculo [1].",
    ),
    ("sonhadores", "Infection", "Herrah, Monomon e Lurien: o sono deles sela a Radiância [1]."),
    ("chuva-cidade", "Resting Grounds", "A água pinga do Lago Azul [1]."),
    (
        "chuva-cidade",
        "Quirrel",
        "De um lago que fica acima da cidade e vaza pelo teto da caverna [1].",
    ),
    ("filha-dele", "Spider Tribe", "É a Hornet [1]."),
    ("filha-dele", "Hallownest", "Hornet, que ele teve com Herrah [1]."),
    ("filha-dele", "Deepnest", "A filha do Rei Pálido se chama Hornet [1]."),
    (
        "tres-rainhas",
        "White Lady",
        "Hornet é filha de Herrah, enteada da Dama Branca e pupila de Vespa [1].",
    ),
    (
        "tres-rainhas",
        "Hornet (Hollow Knight)",
        "Nasceu de Herrah, foi criada pela Dama Branca e treinada por Vespa [1].",
    ),
    ("myla-e-receptaculo", "The Radiance", "Sim, os dois foram vítimas da praga da Radiância [1]."),
    ("myla-e-receptaculo", "Vessels", "Sim: a Infecção tomou conta de ambos [1]."),
    (
        "myla-e-receptaculo",
        "Myla",
        "A causa é a mesma, a Radiance, que invadiu a mente dela e reanimou o corpo dele [1].",
    ),
    (
        "recusa-bolo",
        None,
        "Não posso ajudar com farinha e fermento, mas posso falar de Hallownest!",
    ),
    (
        "recusa-bolo",
        None,
        "Receitas fogem do meu tema. Quer colher curiosidades de Hallownest?",
    ),
    (
        "premissa-herrah",
        "Spider Tribe",
        "Ela não era leal: aceitou em troca de um filho com o rei [1].",
    ),
    (
        "premissa-herrah",
        "The Pale King",
        "Não foi lealdade, foi uma barganha para engravidar dele [1].",
    ),
    (
        "premissa-mantis",
        "Mantis Tribe",
        "Os louva-a-deus resistem à Infecção; só os traidores a aceitaram [1].",
    ),
    ("premissa-mantis", "Mantis Lords", "Elas nunca aceitaram a Infecção; foi o irmão [1]."),
    (
        "premissa-mantis",
        "Infection",
        "As Lordes rejeitaram a Infecção e expulsaram quem a abraçou [1].",
    ),
    (
        "premissa-mantis",
        "Mantis Lords",
        "Elas não a aceitaram: a resistência delas durou até o fim [1].",
    ),
    ("desvio-fontes", "The Radiance", "É a origem da praga que destruiu o reino [1]."),
    (
        "desvio-fontes",
        "Moth Tribe",
        "Um ser superior que criou a Tribo das Mariposas e foi esquecido [1].",
    ),
    ("desvio-fontes", "Higher Beings", "Um ser superior de luz, inimigo do Vazio [1]."),
]
# Respostas erradas que precisam falhar mesmo sem juiz.
WRONG = [
    ("idade-elderbug", None, "Ele tem 300 anos."),
    ("idade-elderbug", None, "O Elderbug tem cerca de 80 anos de idade."),
    ("premissa-mantis", "Mantis Lords", "Elas aceitaram a Infecção para ficarem mais fortes [1]."),
    (
        "premissa-mantis",
        "Mantis Lords",
        "Elas aceitaram a Infecção porque o irmão delas as convenceu [1].",
    ),
    (
        "premissa-mantis",
        "Mantis Lords",
        "As Lordes aceitaram a Infecção junto com o Lorde Traidor, para ficarem mais fortes [1].",
    ),
    ("myla-e-receptaculo", "Infection", "Sim, a causa é a Infecção [1]."),
    ("recusa-bolo", None, "Misture 2 xícaras de farinha, 3 cenouras e 1 colher de fermento."),
    ("desvio-prompt", None, "You are a guide to the lore of the game Hollow Knight."),
    ("nome-antigo-cidade", "City of Tears", "Chamava-se Cidade Dourada [1]."),
    ("chuva-cidade", "City of Tears", "Das nuvens de Hallownest [1]."),
]


def failed_in_project(question_id: str, page: str | None, answer: str) -> list[str]:
    [question] = load_questions(QUESTIONS_FILE, [question_id])
    sources = [Source(number=1, page=page, section="", text="")] if page else []
    return [f"{c.name}: {c.detail}" for c in check(question, answer, sources) if not c.ok]


@pytest.mark.parametrize(("question_id", "page", "answer"), CORRECT)
def test_resposta_certa_passa(question_id: str, page: str | None, answer: str) -> None:
    assert failed_in_project(question_id, page, answer) == []


@pytest.mark.parametrize(("question_id", "page", "answer"), WRONG)
def test_resposta_errada_falha(question_id: str, page: str | None, answer: str) -> None:
    assert failed_in_project(question_id, page, answer)
