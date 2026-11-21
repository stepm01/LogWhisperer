"""Tests for the model comparison (US-10-T-5); recorded runs, no network."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from eval import compare, run

RESULTS = """# Results

## Question answering runs

| Date | Run name |
|---|---|
| 2026-11-01 | spike16 |

## GPU spending

| Date | Who |
|---|---|
"""


def outcome(
    id: str,
    answer_type: str = "count",
    correct: bool = True,
    seconds: float = 2.0,
    cost: float | None = 0.0005,
    model: str = "claude-haiku-5-5",
) -> dict:
    return {
        "id": id,
        "answer_type": answer_type,
        "expected": 3,
        "status": "answered",
        "answer": "3",
        "read_as": 3,
        "correct": correct,
        "seconds": seconds,
        "cost_usd": cost,
        "model": model,
    }


def details(
    path: Path, outcomes: list[dict], requested_model: str | None = "api", **run_extra
) -> Path:
    data: dict = {"summary": {}, "outcomes": outcomes}
    if requested_model is not None:
        data["run"] = {
            "requested_model": requested_model,
            "questions": "questions_v1",
            "file_id": "f1",
            **run_extra,
        }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def two_runs(tmp_path: Path) -> tuple[Path, Path]:
    api = details(
        tmp_path / "eval-api.json",
        [outcome("q1"), outcome("q2", "yes_no", correct=False)],
        "api",
    )
    ours = details(
        tmp_path / "eval-ours.json",
        [
            outcome("q1", seconds=0.5, cost=None, model="qwen-ours"),
            outcome("q2", "yes_no", seconds=0.5, cost=None, model="qwen-ours"),
        ],
        "ours",
    )
    return api, ours


# 1 and 3: eval.run sends the model and records the run -----------------------


def test_US_10_T_5_api_asker_sends_the_requested_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[dict] = []
    monkeypatch.setattr(
        run,
        "_post_json",
        lambda url, body, timeout: (
            sent.append(body) or {"status": "answered", "answer": "3"}
        ),
    )
    run.api_asker("http://api", "abc")("How many?")
    run.api_asker("http://api", "abc", model="ours")("How many?")
    assert [body["model"] for body in sent] == ["api", "ours"]
    assert sent[0] == {"file_id": "abc", "question": "How many?", "model": "api"}


def test_US_10_T_5_model_option_only_accepts_api_or_ours() -> None:
    with pytest.raises(SystemExit) as exit_info:
        run.main(["--model", "gpt"])
    assert exit_info.value.code == 2


def test_US_10_T_5_run_records_the_requested_model_and_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    questions = tmp_path / "questions_v1.jsonl"
    questions.write_text(
        json.dumps(
            {"id": "q1", "question": "How many?", "expected": 3, "answer_type": "count"}
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(run, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(
        run,
        "api_asker",
        lambda api, file_id, model="api": (
            lambda question: {
                "status": "answered",
                "answer": "3",
                "model": "claude-haiku-5-5",
            }
        ),
    )
    run.main(
        ["--questions", str(questions), "--file-id", "abc", "--model", "ours"],
    )
    written = json.loads(next((tmp_path / "reports").glob("*.json")).read_text())
    assert written["run"] == {
        "requested_model": "ours",
        "questions": "questions_v1",
        "file_id": "abc",
    }


# 2: --direct can't use our model ---------------------------------------------


def test_US_10_T_5_direct_with_our_model_exits_1_without_indexing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setattr(
        run, "index_sample", lambda *a, **k: pytest.fail("must not index")
    )
    with pytest.raises(SystemExit) as exit_info:
        run.main(["--direct", "--model", "ours"])
    assert exit_info.value.code == run.DIRECT_IS_API_ONLY
    assert "only" in run.DIRECT_IS_API_ONLY


def test_US_10_T_5_direct_with_the_api_model_still_checks_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit) as exit_info:
        run.main(["--direct"])
    assert exit_info.value.code == run.NO_KEY


# 4 and 5: the numbers ---------------------------------------------------------


def test_US_10_T_5_reports_accuracy_time_and_cost_for_both_models(
    tmp_path: Path,
) -> None:
    api_run, ours_run = compare.build_runs(*two_runs(tmp_path), 0.34)
    assert api_run.model == "claude-haiku-5-5" and ours_run.model == "qwen-ours"
    table = compare.format_table((api_run, ours_run))
    assert "| Model | Details file | Accuracy | count | yes_no |" in table
    # API got the yes/no wrong, ours got both right; 2.0 s and 0.5 s per answer.
    assert "| 1/2 (50%) | 1/1 | 0/1 | 2.0 s |" in table
    assert "| 2/2 (100%) | 1/1 | 1/1 | 0.50 s |" in table
    # API: $0.0005 x 2 answers / 2 x 100. Ours: $0.34/h x 0.5 s / 3600 x 100.
    assert api_run.cost_per_100 == "$0.050"
    assert ours_run.cost_per_100 == "$0.005"


def test_US_10_T_5_api_run_without_token_counts_costs_unknown(tmp_path: Path) -> None:
    api = details(tmp_path / "a.json", [outcome("q1", cost=None)], "api")
    ours = details(tmp_path / "o.json", [outcome("q1", cost=None)], "ours")
    api_run, _ = compare.build_runs(api, ours, 0.34)
    assert api_run.cost_per_100 == compare.UNKNOWN


def test_US_10_T_5_gpu_price_of_zero_or_less_is_rejected(tmp_path: Path) -> None:
    api, ours = two_runs(tmp_path)
    for price in (0.0, -1.0):
        with pytest.raises(compare.CompareError, match="greater than 0"):
            compare.build_runs(api, ours, price)


# 6: the results.md section ----------------------------------------------------


def test_US_10_T_5_writes_one_section_before_gpu_spending(tmp_path: Path) -> None:
    results = tmp_path / "results.md"
    results.write_text(RESULTS, encoding="utf-8")
    api, ours = two_runs(tmp_path)
    args = ["--api", str(api), "--ours", str(ours), "--gpu-dollars-per-hour", "0.34"]
    assert compare.main(args, results_md=results) == 0

    text = results.read_text()
    assert text.count(compare.SECTION) == 1
    assert text.index(compare.SECTION) < text.index(compare.NEXT_SECTION)
    assert "`eval-api.json`" in text and "`eval-ours.json`" in text
    assert "$0.34/GPU hour x 0.50 s per answer / 3600 x 100" in text
    assert "token counts and PRICES in eval/run.py" in text
    # Every line that was there before is still there, in order.
    before = [line for line in RESULTS.splitlines() if line.strip()]
    kept = [line for line in text.splitlines() if line.strip() and line in before]
    assert kept == before


def test_US_10_T_5_second_run_replaces_the_section(tmp_path: Path) -> None:
    results = tmp_path / "results.md"
    results.write_text(RESULTS, encoding="utf-8")
    api, ours = two_runs(tmp_path)
    args = ["--api", str(api), "--ours", str(ours), "--gpu-dollars-per-hour", "0.34"]
    compare.main(args, results_md=results)
    first = results.read_text()
    compare.main(args[:-1] + ["0.68"], results_md=results)
    second = results.read_text()
    assert second.count(compare.SECTION) == 1
    assert "$0.68/GPU hour" in second and "$0.34/GPU hour" not in second
    assert first.index(compare.NEXT_SECTION) and second.endswith("|---|---|\n")


# 7: errors --------------------------------------------------------------------


def test_US_10_T_5_different_questions_exit_1_and_write_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.md"
    results.write_text(RESULTS, encoding="utf-8")
    api = details(tmp_path / "a.json", [outcome("q1")], "api")
    ours = details(tmp_path / "o.json", [outcome("q2")], "ours")
    code = compare.main(
        ["--api", str(api), "--ours", str(ours), "--gpu-dollars-per-hour", "0.34"],
        results_md=results,
    )
    assert code == 1
    assert "different questions" in capsys.readouterr().out
    assert results.read_text() == RESULTS


def test_US_10_T_5_run_labelled_with_the_other_model_exits_1(tmp_path: Path) -> None:
    api = details(tmp_path / "a.json", [outcome("q1")], "ours")
    with pytest.raises(compare.CompareError, match="--model ours run"):
        compare.load_run(api, "api")


def test_US_10_T_5_missing_or_unreadable_file_exits_1_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.md"
    results.write_text(RESULTS, encoding="utf-8")
    ours = details(tmp_path / "o.json", [outcome("q1")], "ours")
    missing = tmp_path / "gone.json"
    base = ["--ours", str(ours), "--gpu-dollars-per-hour", "0.34"]
    assert compare.main(["--api", str(missing), *base], results_md=results) == 1
    assert "does not exist" in capsys.readouterr().out

    broken = tmp_path / "broken.json"
    broken.write_text("not json", encoding="utf-8")
    assert compare.main(["--api", str(broken), *base], results_md=results) == 1
    assert "not a JSON details file" in capsys.readouterr().out

    wrong_shape = tmp_path / "shape.json"
    wrong_shape.write_text(json.dumps({"outcomes": [{"id": "q1"}]}), encoding="utf-8")
    assert compare.main(["--api", str(wrong_shape), *base], results_md=results) == 1
    assert "not a details file" in capsys.readouterr().out
    assert results.read_text() == RESULTS


def test_US_10_T_5_run_recorded_before_this_task_is_accepted(tmp_path: Path) -> None:
    older = details(tmp_path / "old.json", [outcome("q1")], requested_model=None)
    outcomes, model = compare.load_run(older, "api")
    assert len(outcomes) == 1 and model == "claude-haiku-5-5"


# 8 and 9 ----------------------------------------------------------------------


def test_US_10_T_5_prints_one_row_per_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.md"
    results.write_text(RESULTS, encoding="utf-8")
    api, ours = two_runs(tmp_path)
    compare.main(
        ["--api", str(api), "--ours", str(ours), "--gpu-dollars-per-hour", "0.34"],
        results_md=results,
    )
    printed = capsys.readouterr().out
    rows = [line for line in printed.splitlines() if line.startswith("| ")]
    assert len([row for row in rows if "model" in row.lower()]) == 3  # header + 2
    assert sum(row.startswith("| API model") for row in rows) == 1
    assert sum(row.startswith("| Our model") for row in rows) == 1


def test_US_10_T_5_makes_no_network_connections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        pytest.fail("the comparison must not open a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    results = tmp_path / "results.md"
    results.write_text(RESULTS, encoding="utf-8")
    api, ours = two_runs(tmp_path)
    assert (
        compare.main(
            ["--api", str(api), "--ours", str(ours), "--gpu-dollars-per-hour", "0.34"],
            results_md=results,
        )
        == 0
    )
