"""Resumo por modelo, tabela do terminal e relatório em HTML."""

from collections.abc import Iterable
from dataclasses import dataclass
from html import escape
from statistics import mean, median
from typing import Any

from evals.models import Finding, Question, Result, Run

SOLVED = ("sim", "em parte", "não")


@dataclass
class Row:
    model: str
    # Tudo o que foi pedido ao modelo, tenha rodado ou não.
    planned: int
    answered: int
    # Respostas com todas as checagens certas.
    passed: int
    graded: int
    fidelity: float | None
    language: float | None
    solved: dict[str, int]
    median_seconds: float | None
    worst_seconds: float | None
    median_first_text: float | None
    input_tokens: int
    output_tokens: int
    allowance: float | None


def summarize(run: Run) -> list[Row]:
    planned = len(run.questions) * run.repeat
    return [
        _row(model, planned, [r for r in run.results if r.model == model]) for model in run.models
    ]


def _row(model: str, planned: int, results: list[Result]) -> Row:
    answered = [r for r in results if r.error is None]
    verdicts = [r.verdict for r in results if r.verdict]
    seconds = [r.seconds for r in answered]
    first_text = [r.first_text_seconds for r in answered if r.first_text_seconds is not None]
    usage = [u for r in results for u in r.usage]
    return Row(
        model=model,
        planned=planned,
        answered=len(answered),
        passed=sum(all(c.ok for c in r.checks) for r in answered),
        graded=len(verdicts),
        fidelity=mean(v.fidelity for v in verdicts) if verdicts else None,
        language=mean(v.language for v in verdicts) if verdicts else None,
        solved={option: sum(v.solved == option for v in verdicts) for option in SOLVED},
        median_seconds=median(seconds) if seconds else None,
        worst_seconds=max(seconds, default=None),
        median_first_text=median(first_text) if first_text else None,
        input_tokens=int(_total(usage, "prompt_tokens") or 0),
        output_tokens=int(_total(usage, "completion_tokens") or 0),
        allowance=opencode_total(usage, "allowance"),
    )


def opencode_total(usage: Iterable[dict[str, Any]], field: str) -> float | None:
    """Soma de um campo de `usage.opencode`; None se o provedor não informou."""
    return _total([u["opencode"] for u in usage if isinstance(u.get("opencode"), dict)], field)


def _total(items: Iterable[dict[str, Any]], field: str) -> float | None:
    values = [v for item in items if isinstance(v := item.get(field), int | float)]
    return sum(values) if values else None


HEADERS = (
    "modelo",
    "respondeu",
    "passou nas checagens",
    "julgadas",
    "fidelidade",
    "idioma",
    "resolveu (sim/parte/não)",
    "tempo mediano",
    "pior tempo",
    "1º texto",
    "tokens (entrada/saída)",
    "cota (US$)",
)


def _cells(row: Row) -> tuple[str, ...]:
    return (
        row.model,
        f"{row.answered}/{row.planned}",
        f"{row.passed}/{row.planned}",
        f"{row.graded}/{row.planned}",
        _number(row.fidelity),
        _number(row.language),
        "/".join(str(n) for n in row.solved.values()) if row.graded else "-",
        _number(row.median_seconds, "s"),
        _number(row.worst_seconds, "s"),
        _number(row.median_first_text, "s"),
        f"{row.input_tokens}/{row.output_tokens}",
        "-" if row.allowance is None else f"{row.allowance:.4f}",
    )


def _number(value: float | None, unit: str = "") -> str:
    return "-" if value is None else f"{value:.1f}{unit}"


def render_table(run: Run) -> str:
    rows = [HEADERS, *(_cells(row) for row in summarize(run))]
    widths = [max(len(row[i]) for row in rows) for i in range(len(HEADERS))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def notes(run: Run) -> list[str]:
    found = [
        f"{model} não foi avaliado até o fim: {why}" for model, why in run.failed_models.items()
    ]
    if run.stopped:
        found.insert(0, f"Rodada incompleta: {run.stopped}.")
    if run.judge is None:
        found.append("Rodada sem juiz: só as checagens automáticas.")
    elif run.judge in run.models:
        found.append(f"O juiz ({run.judge}) também é um dos avaliados e pode favorecer a si mesmo.")
    if run.judge:
        found += [
            f"As médias de {row.model} usam só {row.graded} de {row.planned} respostas: as outras "
            "deram erro, ficaram sem nota ou não rodaram."
            for row in summarize(run)
            if row.graded < row.planned and row.model not in run.failed_models
        ]
    if run.repeat == 1:
        found.append(
            "Cada pergunta foi feita uma vez só: diferença pequena entre modelos é ruído. "
            "Para comparar melhor, use REPEAT=3."
        )
    return found


STYLE = """
:root { color-scheme: light dark; --line: light-dark(#d5d9e0, #3a404c);
  --card: light-dark(#fff, #1d2129); --soft: light-dark(#5a6372, #a3adbd);
  --bad: light-dark(#a3261c, #ff9d92); }
body { font: 16px/1.55 system-ui, sans-serif; margin: 0 auto; padding: 24px; max-width: 1500px;
  background: light-dark(#f5f6f8, #14171d); color: light-dark(#1b1f27, #e7eaf0); }
h2 { margin: 48px 0 4px; } h3, h4 { margin: 0 0 8px; } h4 { margin-top: 16px; font-size: 14px; }
.soft { color: var(--soft); } .bad { color: var(--bad); } .scroll { overflow-x: auto; }
table { border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--line);
  white-space: nowrap; font-variant-numeric: tabular-nums; }
th { white-space: normal; vertical-align: bottom; }
.answers { display: grid; grid-auto-flow: column; grid-auto-columns: minmax(320px, 1fr);
  gap: 16px; margin-top: 16px; }
article { background: var(--card); border: 1px solid var(--line); border-radius: 8px;
  padding: 16px; margin-bottom: 16px; overflow-wrap: anywhere; }
.text { white-space: pre-wrap; } ul { padding-left: 20px; margin: 0; }
details { margin-top: 16px; font-size: 14px; }
"""


def render_html(run: Run) -> str:
    """Página única. Todo texto que não é fixo passa por escape()."""
    header = "".join(f"<th>{escape(name)}</th>" for name in HEADERS)
    rows = "".join(
        "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in _cells(row)) + "</tr>"
        for row in summarize(run)
    )
    judge_usage = [u for r in run.results for u in r.judge_usage]
    judge_cost = opencode_total(judge_usage, "allowance")
    about = f"{run.started_at} · juiz: {run.judge or 'sem juiz'}"
    if judge_cost is not None:
        about += f" (cota usada pelo juiz: US$ {judge_cost:.4f})"
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evals do chat</title>
<style>{STYLE}</style>
</head>
<body>
<h1>Evals do chat</h1>
<p class="soft">{escape(about)}</p>
<ul>{"".join(f"<li>{escape(note)}</li>" for note in notes(run))}</ul>
<h2>Resumo</h2>
<div class="scroll"><table><thead><tr>{header}</tr></thead><tbody>{rows}</tbody></table></div>
<p class="soft">Passou nas checagens: respostas com todas as checagens automáticas certas; erro conta
como falha. Fidelidade e idioma: média de 1 a 5, dada pelo juiz só às respostas que ele
conseguiu avaliar. Tempos: só das respostas sem erro. Cota: o que o provedor informou descontar do
plano (campo allowance).</p>
{"".join(_question(run, question) for question in run.questions)}
</body>
</html>
"""


def _question(run: Run, question: Question) -> str:
    history = "".join(
        f'<p class="soft">Antes: {escape(t.question)} — {escape(t.answer)}</p>'
        for t in question.history
    )
    columns = "".join(
        f"<div><h3>{escape(model)}</h3>{''.join(map(_answer, results)) or '<p>Sem resposta.</p>'}"
        "</div>"
        for model in run.models
        if (results := [r for r in run.results if (r.model, r.question_id) == (model, question.id)])
        or model not in run.failed_models
    )
    return f"""<section>
<h2>{escape(question.question)}</h2>
<p class="soft">{escape(question.id)} · esperado: {escape(question.expected)}</p>
{history}
<div class="scroll"><div class="answers">{columns}</div></div>
</section>
"""


def _answer(result: Result) -> str:
    if result.error is not None:
        return f'<article><p class="bad">Erro: {escape(result.error)}</p></article>'
    if verdict := result.verdict:
        grades = (
            f"Fidelidade {verdict.fidelity} · idioma {verdict.language} · "
            f"resolveu: {verdict.solved}"
        )
        if verdict.discarded:
            grades += f" · {verdict.discarded} apontamento(s) do juiz descartado(s)"
    else:
        grades = f"sem nota: {result.judge_error or 'não julgada'}"
    failed = [f"{c.name} ({c.detail})" if c.detail else c.name for c in result.checks if not c.ok]
    sources = "".join(
        f"<p><strong>[{s.number}] {escape(s.page)} | {escape(s.section)}</strong><br>"
        f'<span class="text">{escape(s.text)}</span></p>'
        for s in result.sources
    )
    return f"""<article>
<p class="text">{escape(result.answer.strip())}</p>
<p class="soft">{escape(grades)}<br>{result.seconds:.1f}s, primeiro texto em \
{_number(result.first_text_seconds, "s")}</p>
{_list("Checagens que falharam", failed)}
{_list("Sem apoio nos trechos", _findings(verdict.unsupported if verdict else []))}
{_list("Erros de idioma", _findings(verdict.language_errors if verdict else []))}
<details><summary>{len(result.sources)} trecho(s) citado(s), {len(result.searches)} busca(s)\
</summary><p>Buscas: {escape("; ".join(result.searches)) or "nenhuma"}</p>{sources}</details>
</article>
"""


def _findings(findings: list[Finding]) -> list[str]:
    return [f"“{f.quote}”: {f.problem}" for f in findings]


def _list(title: str, items: list[str]) -> str:
    if not items:
        return ""
    entries = "".join(f"<li>{escape(item)}</li>" for item in items)
    return f'<h4 class="bad">{escape(title)}</h4><ul>{entries}</ul>'
