from pathlib import Path

from app.services.wiki import parse_page, read_pages

PAGE = """{{HK Infobox NPC|name = Quirrel}}
{{Quote|No cost too great.|The [[Pale King]]}}

<b>Quirrel</b> is a [[Bugs|wandering bug]].<ref>[[Elderbug]]: "nota"</ref>
[[File:Quirrel.png|thumb|A legenda]]

<h2> Background </h2>
He served [[Monomon the Teacher|Monomon]].<ref name=a/>

== In-game Events ==
=== [[Deepnest]] ===
He fights.<div class="hidden">

== Rewards ==
Uma tabela.

{{TabbedDialogue
|Title1 = Encontro
|Title1_Event1 = First meeting
|Title1_Dialogue1 = Hello there!<br/>
You're a short one.
}}

== Gallery ==
Texto da galeria

=== Sub ===
Texto da subgaleria

== Trivia ==
* A fact.
"""


def sections(text: str) -> dict[str, str]:
    return {p.section: p.text for p in parse_page("Quirrel", 7, text)}


def test_separa_secoes_e_descarta_as_que_nao_sao_lore() -> None:
    assert list(sections(PAGE)) == [
        "",
        "Background",
        "In-game Events > Deepnest",
        "Dialogue",
        "Trivia",
    ]


def test_limpa_a_marcacao_e_mantem_a_citacao() -> None:
    result = sections(PAGE)

    assert result[""] == ("“No cost too great.” — The Pale King\n\nQuirrel is a wandering bug.")
    assert result["Background"] == "He served Monomon."
    assert result["In-game Events > Deepnest"] == "He fights."
    assert result["Trivia"] == "A fact."


def test_dialogo_vira_secao_propria_mesmo_depois_de_secao_descartada() -> None:
    assert sections(PAGE)["Dialogue"] == ("First meeting\nHello there!\nYou're a short one.")


def test_extrai_o_texto_dos_lore_tablets() -> None:
    table = """== [[Ancient Basin]] ==
<section begin="Ancient Basin" />
{| class="article-table"
|-
! style="width: 40rem;" | Text
! Tablet
|-
|
Higher beings, these words<br>
are for you alone.
| [[File:Lore 1.png|80px]]
|}
<section end="Ancient Basin" />
"""

    assert sections(table) == {"Ancient Basin": "Higher beings, these words\nare for you alone."}


def test_divide_secao_longa_entre_paragrafos() -> None:
    paragraph = "word " * 150
    passages = parse_page("P", 1, "\n\n".join([paragraph] * 4))

    assert len(passages) == 4
    assert all(len(p.text) < 1200 for p in passages)


def test_url_da_fonte() -> None:
    [passage] = parse_page("King's Pass?", 7, "Text.")

    assert passage.url == "https://hollowknight.wiki/w/King%27s_Pass%3F"
    assert passage.revision_id == 7


def export(*pages: tuple[str, int, str]) -> str:
    body = "".join(
        f"<page><title>{title}</title><revision><id>{rev}</id><text>{text}</text></revision></page>"
        for title, rev, text in pages
    )
    return f'<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">{body}</mediawiki>'


def test_le_a_pasta_fica_com_a_revisao_nova_e_ignora_paginas_sem_conteudo(tmp_path: Path) -> None:
    (tmp_path / "1.xml").write_text(export(("Hornet", 5, "novo"), ("Void", 1, "void")))
    (tmp_path / "2.xml").write_text(
        export(
            ("Hornet", 3, "velho"),
            ("Pale King", 1, "#REDIRECT [[The Pale King]]"),
            ("Shade", 1, "{{Disambiguation|A|B}}"),
        )
    )

    assert read_pages(tmp_path) == {"Hornet": (5, "novo"), "Void": (1, "void")}
