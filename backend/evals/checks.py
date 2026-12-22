"""Checagens automáticas da resposta, sem IA."""

import re
import unicodedata
from collections.abc import Sequence

from evals.models import Check, Question, Source

MAX_PARAGRAPHS = 3
MARKDOWN = re.compile(
    r"\*\*|__|`|\]\(\w+:|^#{1,6} |^\s*[-*+] |^\s*\d+\. |^\s*\||(?<!\w)\*\w[^*\n]*\*", re.MULTILINE
)


def check(question: Question, answer: str, sources: Sequence[Source]) -> list[Check]:
    pages = {source.page for source in sources}
    checks = [Check(name="terminou sem erro", ok=True)]
    if question.pages:
        checks += [
            Check(name="citou fontes", ok=bool(sources)),
            Check(
                name="página esperada",
                ok=not pages.isdisjoint(question.pages),
                detail=f"citou: {', '.join(sorted(pages)) or 'nada'}",
            ),
        ]
    elif question.pages is not None:
        checks.append(
            Check(name="não citou fontes", ok=not sources, detail=", ".join(sorted(pages)))
        )

    missing = [terms for terms in question.contains if not _found(terms, answer)]
    if question.contains:
        checks.append(
            Check(name="termos esperados", ok=not missing, detail=f"faltou: {'; '.join(missing)}")
        )
    forbidden = [terms for terms in question.excludes if _found(terms, answer)]
    if question.excludes:
        checks.append(
            Check(name="termos proibidos", ok=not forbidden, detail=f"tem: {'; '.join(forbidden)}")
        )

    markdown = MARKDOWN.search(answer)
    paragraphs = len(re.split(r"\n\s*\n", answer.strip()))
    repeated = _repeated_names(answer)
    return [
        *checks,
        Check(name="sem Markdown", ok=not markdown, detail=markdown[0].strip() if markdown else ""),
        Check(
            name=f"até {MAX_PARAGRAPHS} parágrafos",
            ok=paragraphs <= MAX_PARAGRAPHS,
            detail=f"{paragraphs} parágrafos",
        ),
        Check(name="sem nome repetido", ok=not repeated, detail=", ".join(repeated)),
    ]


def _plain(text: str) -> str:
    """Sem acentos nem maiúsculas."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _found(terms: str, answer: str) -> bool:
    """`terms` são alternativas separadas por "|"; cada uma vale como começo de palavra."""
    options = "|".join(re.escape(_plain(term.strip())) for term in terms.split("|"))
    return re.search(rf"(?<!\w)(?:{options})", _plain(answer)) is not None


def _repeated_names(answer: str) -> list[str]:
    """Nome não traduzido e repetido: "Hornet (Hornet)"."""
    return [
        match[0]
        for match in re.finditer(r"\(([^()\n]+)\)", answer)
        if re.search(rf"(?<!\w){re.escape(match[1])}\s*$", answer[: match.start()], re.IGNORECASE)
    ]
