"""Tests for eval/run.py with a fake ask API; no backend, LLM or key needed."""

import itertools
from datetime import date
from pathlib import Path

import pytest

from eval import run

QUESTIONS = [
    {"id": "q1", "question": "How many?", "expected": 3, "answer_type": "count"},
    {"id": "q2", "question": "Any ERROR?", "expected": False, "answer_type": "yes_no"},
    {
        "id": "q3",
        "question": "First line?",
        "expected": "2008-11-09T20:35:33",
        "answer_type": "time",
    },
    {"id": "q4", "question": "Broken?", "expected": 1, "answer_type": "count"},
]

USAGE = {"input_tokens": 1000, "output_tokens": 200}


def fake_ask(question: str) -> dict:
    answers = {
        "How many?": {
            "status": "answered",
            "answer": "There are 3 lines (lines 4, 5, 6).",
        },
        "Any ERROR?": {"status": "answered", "answer": "Yes, 2 of them."},  # wrong
        "First line?": {"status": "no_match", "answer": "I don't know."},
        "Broken?": None,
    }
    response = answers[question]
    if response is None:
        raise RuntimeError("HTTP 502: The language model is unavailable.")
    return {**response, "model": "claude-haiku-5-5", "usage": USAGE}


def ticking_clock(step: float = 0.5):
    counter = itertools.count()
    return lambda: next(counter) * step


def test_evaluate_scores_each_question_and_survives_errors() -> None:
    outcomes = run.evaluate(QUESTIONS, fake_ask, clock=ticking_clock())
    assert [(o.id, o.status, o.correct) for o in outcomes] == [
        ("q1", "answered", True),
        ("q2", "answered", False),
        ("q3", "no_match", False),  # not answered counts as wrong
        ("q4", "error", False),
    ]
    assert outcomes[0].read_as == 3
    assert outcomes[3].answer.startswith("RuntimeError: HTTP 502")
    assert all(o.seconds == 0.5 for o in outcomes)


def test_summarize() -> None:
    summary = run.summarize(
        run.evaluate(QUESTIONS[:3], fake_ask, clock=ticking_clock())
    )
    assert (summary.correct, summary.total) == (1, 3)
    assert summary.accuracy == pytest.approx(1 / 3)
    assert summary.avg_seconds == 0.5
    # Haiku 5.5: 1000 * $0.10 + 200 * $0.50 per million tokens = $0.0002 a question
    assert summary.total_cost_usd == pytest.approx(3 * 0.0002)
    assert summary.by_type == {"count": "1/1", "time": "0/1", "yes_no": "0/1"}
    assert summary.by_status == {"answered": 2, "no_match": 1}


def test_cost_is_unknown_without_token_counts() -> None:
    assert run.question_cost({"model": "claude-haiku-5-5"}) is None
    assert run.question_cost({"model": "some-new-model", "usage": USAGE}) is None
    summary = run.summarize(run.evaluate(QUESTIONS, fake_ask, clock=ticking_clock()))
    assert summary.total_cost_usd is None  # the errored question has no usage


def test_results_row() -> None:
    summary = run.Summary(
        correct=24,
        total=30,
        avg_seconds=2.345,
        total_cost_usd=0.006,
        by_type={},
        by_status={},
    )
    row = run.results_row(
        summary,
        run_name="eval-v1",
        who="@me",
        model="claude-haiku-5-5",
        what_changed="First run",
        today=date(2026, 11, 2),
    )
    assert row == (
        "| 2026-11-02 | eval-v1 | @me | `claude-haiku-5-5` | First run | 24/30 (80%) | "
        "2.3 s | $0.020 | — | — |"
    )


def test_add_results_row_appends_to_the_question_table(tmp_path: Path) -> None:
    results = tmp_path / "results.md"
    results.write_text(
        "## Anomaly detection runs\n\n| Date | Run name | x |\n|---|---|---|\n| a | b | c |\n\n"
        "## Question answering runs\n\n"
        f"{run.QA_TABLE_HEADER} Avg. time |\n|---|---|\n| old | row |\n\n## GPU spending\n"
    )
    run.add_results_row("| new | row |", results)
    text = results.read_text()
    assert "| old | row |\n| new | row |\n\n## GPU spending" in text
    assert text.count("| new | row |") == 1


def test_api_asker_posts_the_question_and_file(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = {}

    def fake_post(url: str, body: dict, timeout: float) -> dict:
        sent.update(url=url, body=body)
        return {"status": "answered", "answer": "ok"}

    monkeypatch.setattr(run, "_post_json", fake_post)
    run.api_asker("http://api", "abc")("How many?")
    assert sent == {
        "url": "http://api/api/ask",
        "body": {"file_id": "abc", "question": "How many?", "model": "api"},
    }


def test_record_needs_who() -> None:
    with pytest.raises(SystemExit):
        run.main(["--record", "first run"])


def test_describe_miss_shows_only_the_difference_for_lists() -> None:
    outcome = run.Outcome(
        id="q", answer_type="list", expected=["a.B", "c.D", "e.F"], status="answered", answer="",
        read_as=["a.B", "x.Y"], correct=False, seconds=0, cost_usd=None, model="",
    )  # fmt: skip
    assert run.describe_miss(outcome) == 'missing ["c.D", "e.F"], extra ["x.Y"]'


def test_describe_miss_for_other_types() -> None:
    outcome = run.Outcome(
        id="q", answer_type="count", expected=3, status="answered", answer="",
        read_as=4, correct=False, seconds=0, cost_usd=None, model="",
    )  # fmt: skip
    assert run.describe_miss(outcome) == "expected 3, read 4"


def test_malformed_time_answer_is_wrong_and_the_run_continues() -> None:
    questions = [
        {"id": "t1", "question": "Last WARN?", "expected": "2008-11-11T10:14:18",
         "answer_type": "time"},
        {"id": "t2", "question": "How many?", "expected": 3, "answer_type": "count"},
    ]  # fmt: skip
    answers = {
        "Last WARN?": "The last WARN is 081111 250000.",
        "How many?": "There are 3 lines.",
    }

    def ask(question: str) -> dict:
        return {"status": "answered", "answer": answers[question]}

    outcomes = run.evaluate(questions, ask, clock=ticking_clock())

    assert [(o.id, o.status, o.correct, o.read_as) for o in outcomes] == [
        ("t1", "answered", False, None),
        ("t2", "answered", True, 3),
    ]


def test_yes_no_scoring_sees_the_question() -> None:
    question = {
        "id": "y1",
        "question": "Were any WARN lines logged?",
        "expected": False,
        "answer_type": "yes_no",
    }

    def ask(_: str) -> dict:
        return {
            "status": "answered",
            "answer": "There are no WARN lines; 776 INFO lines were logged.",
        }

    [outcome] = run.evaluate([question], ask, clock=ticking_clock())

    assert (outcome.correct, outcome.read_as) == (True, False)
