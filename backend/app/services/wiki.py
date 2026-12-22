"""Lê o XML exportado da Hollow Knight Wiki e divide as páginas em trechos."""

import re
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

import mwparserfromhell
from defusedxml.ElementTree import parse as parse_xml
from mwparserfromhell.nodes import Template

from app.models import Passage

MAX_CHARS = 1200

# Seções de jogo ou de imagem, sem lore. As subseções delas também saem.
SKIPPED_SECTIONS = {
    "achievements",
    "behaviour and tactics",
    "gallery",
    "goods",
    "health and soul",
    "how to access",
    "location",
    "locations",
    "map of hallownest",
    "rewards",
    "tips",
    "upgrades and equipment",
}

HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$", re.M)
HTML_HEADING = re.compile(r"<h([2-6])[^>]*>\s*(.*?)\s*</h\1>", re.S | re.I)
# O <ref/> vazio vem primeiro, senão o par casaria até o próximo </ref>.
NOISE = re.compile(
    r"<ref[^>]*/>|<ref[^>]*>.*?</ref>|<gallery[^>]*>.*?</gallery>|<section [^>]*/>|<!--.*?-->",
    re.S | re.I,
)
TABLE_MARKUP = re.compile(r"^(\{\||\|\}|\|-|!).*$", re.M)
TABLE_CELL = re.compile(r"^\|(?:[^|\[\]{}\n]*=[^|\[\]{}\n]*\|)?", re.M)
DIALOGUE_PARAM = re.compile(r"Title\d+_(Event|Dialogue)\d+")

Pages = dict[str, tuple[int, str]]


def read_pages(folder: Path) -> Pages:
    """Título -> (revisão, wikitexto) de todos os XML da pasta, na revisão mais nova."""
    pages: Pages = {}
    for path in sorted(folder.glob("*.xml")):
        for page in parse_xml(path).iterfind("{*}page"):
            title = page.findtext("{*}title", "")
            revision = int(page.findtext("{*}revision/{*}id", ""))
            text = page.findtext("{*}revision/{*}text", "")
            if text.lstrip().upper().startswith("#REDIRECT") or "{{Disambiguation" in text:
                continue
            if title not in pages or revision > pages[title][0]:
                pages[title] = (revision, text)
    return pages


def parse_page(title: str, revision_id: int, wikitext: str) -> list[Passage]:
    url = "https://hollowknight.wiki/w/" + quote(title.replace(" ", "_"), safe="/()!,:")
    return [
        Passage(page=title, section=section, text=text, url=url, revision_id=revision_id)
        for section, body in _split_sections(wikitext)
        for text in _split_text(_clean(body))
    ]


def _wiki_heading(match: re.Match[str]) -> str:
    marks = "=" * int(match[1])
    return f"\n{marks} {match[2]} {marks}\n"


def _split_sections(wikitext: str) -> Iterator[tuple[str, str]]:
    wikitext = NOISE.sub("", wikitext)
    wikitext = HTML_HEADING.sub(_wiki_heading, wikitext)
    # A wiki põe o diálogo solto no fim de qualquer seção, até das descartadas.
    wikitext = wikitext.replace("{{TabbedDialogue", "\n== Dialogue ==\n{{TabbedDialogue")
    # split com 2 grupos: [introdução, nível, título, corpo, nível, título, corpo, ...]
    intro, *rest = HEADING.split(wikitext)
    yield "", intro
    path: list[tuple[int, str]] = []
    for marks, heading, body in zip(rest[::3], rest[1::3], rest[2::3], strict=True):
        level = len(marks)
        path = [item for item in path if item[0] < level] + [(level, _clean(heading))]
        if not any(name.lower() in SKIPPED_SECTIONS for _, name in path):
            yield " > ".join(name for _, name in path), body


def _clean(wikitext: str) -> str:
    text = TABLE_CELL.sub("", TABLE_MARKUP.sub("", _expand(wikitext)))
    text = re.sub(r"<br\s*/?>\n?|<hr\s*/?>", "\n", text, flags=re.I)
    text = str(mwparserfromhell.parse(text).strip_code())
    text = re.sub(r"</?[a-z][^>]*>", "", text, flags=re.I)  # tags sem par
    text = re.sub(r"^[*#:;]+\s*", "", text, flags=re.M)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _expand(wikitext: str) -> str:
    """Troca cada template pelo texto útil dele e remove imagens."""
    code = mwparserfromhell.parse(wikitext)
    for link in code.filter_wikilinks(recursive=code.RECURSE_OTHERS):
        if re.match(r"\s*(File|Image|Category|[a-z-]{2,5}):", str(link.title)):
            code.remove(link)
    for template in code.filter_templates(recursive=code.RECURSE_OTHERS):
        code.replace(template, _template_text(template))
    return str(code)


def _template_text(template: Template) -> str:
    name = str(template.name).strip()
    if name == "TabbedDialogue":
        values = [
            _expand(str(param.value)).strip()
            for param in template.params
            if DIALOGUE_PARAM.fullmatch(str(param.name).strip())
        ]
        return "\n\n" + "\n".join(values) + "\n\n"
    if name == "Quote" and template.has(1):
        source = f" — {_expand(str(template.get(2).value)).strip()}" if template.has(2) else ""
        return f"\n\n“{_expand(str(template.get(1).value)).strip()}”{source}\n\n"
    if name in ("HK DN", "HTalk", "Disclaimer") and template.has(1):
        return _expand(str(template.get(1).value))
    if name == "lang" and template.has(2):
        return str(template.get(2).value)
    return ""


def _split_text(text: str) -> Iterator[str]:
    """Junta parágrafos (ou linhas, em diálogos longos) até MAX_CHARS."""
    chunk = ""
    for paragraph in text.split("\n\n"):
        pieces = [paragraph] if len(paragraph) <= MAX_CHARS else paragraph.split("\n")
        for i, piece in enumerate(pieces):
            separator = "\n\n" if i == 0 else "\n"
            if chunk and len(chunk) + len(separator) + len(piece) > MAX_CHARS:
                yield chunk
                chunk = ""
            chunk = f"{chunk}{separator}{piece}" if chunk else piece
    if chunk:
        yield chunk
