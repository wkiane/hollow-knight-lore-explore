from typing import Any

from evals.models import Check, Finding, PastTurn, Question, Result, Run, Source, Verdict
from evals.report import notes, render_html, render_table, summarize

XSS = "<script>alert('x')</script>"


def usage(allowance: float | None = None) -> dict[str, Any]:
    tokens = {"prompt_tokens": 100, "completion_tokens": 10}
    return tokens | ({"opencode": {"allowance": allowance}} if allowance is not None else {})


def verdict(**changes: Any) -> Verdict:
    base = {
        "fidelity": 5,
        "unsupported": [],
        "language": 4,
        "language_errors": [],
        "solved": "sim",
    }
    return Verdict.model_validate(base | changes)


def result(model: str = "m1", **changes: Any) -> Result:
    base = {
        "model": model,
        "question_id": "q",
        "repeat": 1,
        "answer": "Resposta",
        "checks": [Check(name="sem Markdown", ok=True)],
        "seconds": 1.0,
        "first_text_seconds": 0.5,
        "usage": [usage(0.25), usage(0.25)],
        "verdict": verdict(),
    }
    return Result.model_validate(base | changes)


def run(*results: Result, **changes: Any) -> Run:
    base = {
        "started_at": "22/12/2026 10:00",
        "models": sorted({r.model for r in results}) or ["m1"],
        "judge": "juiz",
        "repeat": 1,
        "questions": [Question(id="q", question="Quem?", expected="Alguém")],
        "results": results,
    }
    return Run.model_validate(base | changes)


def test_resumo_por_modelo() -> None:
    failed_check = [Check(name="a", ok=True), Check(name="b", ok=False)]
    [m1, m2] = summarize(
        run(
            result(seconds=1),
            result(seconds=9, checks=failed_check, verdict=verdict(fidelity=2, solved="não")),
            result(seconds=2, verdict=None, judge_error="fora do formato"),
            result(answer="", error="500", checks=[Check(name="c", ok=False)], verdict=None),
            result("m2", usage=[usage()]),
            repeat=5,
        )
    )

    # Sobre tudo o que foi pedido: erro e pergunta que não rodou contam como falha.
    assert (m1.answered, m1.passed, m1.planned) == (3, 2, 5)
    assert (m1.fidelity, m1.language, m1.graded) == (3.5, 4, 2)
    assert m1.solved == {"sim": 1, "em parte": 0, "não": 1}
    # O tempo de quem deu erro não conta.
    assert (m1.median_seconds, m1.worst_seconds, m1.median_first_text) == (2, 9, 0.5)
    assert (m1.input_tokens, m1.output_tokens, m1.allowance) == (800, 80, 2.0)
    assert m2.allowance is None


def test_mostra_quantas_respostas_foram_julgadas() -> None:
    graded = [result() for _ in range(2)]
    missing = [result(verdict=None, judge_error="fora do formato") for _ in range(14)]
    complete = [result("m2") for _ in range(16)]
    partial = run(*graded, *missing, *complete, repeat=16)

    assert "2/16" in render_table(partial)
    assert "<td>2/16</td>" in render_html(partial)
    [warning] = [note for note in notes(partial) if "médias" in note]
    assert "m1" in warning
    assert "2 de 16" in warning
    without_judge = run(result(verdict=None), judge=None)
    assert not any("médias" in note for note in notes(without_judge))


def test_resumo_de_modelo_sem_nenhuma_resposta() -> None:
    [row] = summarize(run(failed_models={"m1": "não existe"}))

    assert (row.answered, row.fidelity, row.median_seconds) == (0, None, None)
    assert "m1" in render_table(run(failed_models={"m1": "não existe"}))


def test_relatorio_escapa_tudo_o_que_vem_de_fora() -> None:
    hostile = result(
        XSS,
        answer=XSS,
        searches=[XSS],
        sources=[Source(number=1, page=XSS, section=XSS, text=XSS)],
        checks=[Check(name="sem Markdown", ok=False, detail=XSS)],
        verdict=verdict(
            unsupported=[Finding(quote=XSS, problem=XSS)],
            language_errors=[Finding(quote=XSS, problem=XSS)],
        ),
    )
    broken = result(XSS, answer="", error=XSS, verdict=None, judge_error=XSS)
    question = Question(
        id="q", question=XSS, expected=XSS, history=[PastTurn(question=XSS, answer=XSS)]
    )

    html = render_html(
        run(
            hostile,
            broken,
            questions=[question],
            judge=XSS,
            failed_models={XSS: XSS},
            stopped=XSS,
        )
    )

    assert "&lt;script&gt;" in html
    assert "<script" not in html


def test_relatorio_mostra_problemas_lado_a_lado() -> None:
    html = render_html(
        run(
            result(
                checks=[Check(name="termos esperados", ok=False, detail="faltou: wyrm")],
                verdict=verdict(
                    unsupported=[Finding(quote="gosta de chá", problem="sem apoio")],
                    language_errors=[Finding(quote="os menina", problem="concordância")],
                ),
            ),
            result("m2", answer="Outra", verdict=None, judge_error="fora do formato"),
            result("m2", answer="", error="500: caiu", verdict=None),
        )
    )

    for text in ("Resposta", "Outra", "termos esperados", "faltou: wyrm", "gosta de chá"):
        assert text in html
    for text in ("os menina", "concordância", "sem nota", "fora do formato", "500: caiu"):
        assert text in html


def test_avisos() -> None:
    noise = "diferença pequena"
    once = render_html(run(result()))
    self_judged = render_html(run(result(), judge="m1", repeat=3, stopped="limite de uso atingido"))

    assert noise in once
    assert "também é um dos avaliados" not in once
    assert noise not in self_judged
    assert "também é um dos avaliados" in self_judged
    assert "limite de uso atingido" in self_judged
    assert "sem juiz" in render_html(run(result(verdict=None), judge=None))
