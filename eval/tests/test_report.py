"""US-6-T-3: python -m eval.report puts question accuracy next to detector F1.

Every test works on temporary copies of the details folder, docs/results.md and
the report file, so the real ones are never touched.
"""

import json
import os
import socket
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from eval import report

NOW = datetime(2026, 11, 18, 21, 0, 5, tzinfo=UTC)

RESULTS_MD = """\
# Results

## Current models used by the app

| Task | Run | Split | Test score | Chosen because |
|---|---|---|---|---|
| Anomaly detection | — | — | — | Catches the most anomalies (#62) |
| Question answering | — | — | — | — |
| Root-cause summaries | — | — | — | Not scored yet |

## Anomaly detection runs

| Date | Run name | Who | Dataset / split | What changed | Precision | Recall | F1 | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| 2026-10-23 | spike17-unseen-vector | @stepm01 | HDFS / hdfs_v1 | Lookup rule ([#17](x)) | 0.995 | 0.985 | 0.990 | — | — |
| 2026-11-01 | deeplog-hdfs-v1 | @stanleys12 | HDFS / hdfs_v1 | LSTM ([#61](y)) | 0.883 | 0.912 | 0.897 | [run](r) | [model](m) |
| 2026-11-08 | spike17-unseen-vector-v2 | @Gantaaa | HDFS / hdfs_v2 | Lookup rule, v2 | 0.956 | 1.000 | 0.978 | — | — |
| 2026-11-09 | deeplog-hdfs-v2 | @stanleys12 | HDFS / hdfs_v2 | LSTM, v2 | 0.726 | 0.998 | 0.841 | — | — |
| 2026-11-13 | deeplog-hdfs-v2 | @stanleys12 | HDFS / hdfs_v2 | LSTM, v2, rerun | 0.726 | 0.996 | 0.840 | [run](r) | [model](m) |

**A note that must survive.** Not a table row.

## Question answering runs

| Date | Run name | Who | Model | What changed | Accuracy | Avg. time per answer | Cost per 100 questions | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-01 | spike16-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | Spike | 5/5 | 2.2 s | $0.025 | — | — |
"""

DETAILS = {
    "summary": {
        "correct": 24,
        "total": 30,
        "avg_seconds": 3.1,
        "total_cost_usd": 0.004,
        "by_type": {"count": "11/12", "list": "5/7", "time": "4/6", "yes_no": "4/5"},
        "by_status": {"answered": 28, "no_match": 2},
    },
    "outcomes": [
        {"id": "q001", "model": "claude-haiku-5-5"},
        {"id": "q002", "model": "claude-haiku-5-5"},
        {"id": "q003", "model": ""},
    ],
}
RUN_NAME = "eval-questions_v1-claude-haiku-5-5-2026-11-18"

LOOKUP_SPLITS = {
    "hdfs_v1": {"precision": 0.995, "recall": 0.985, "f1": 0.990},
    "hdfs_v2": {"precision": 0.956, "recall": 1.000, "f1": 0.978},
}


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the report at temporary copies of its inputs and output."""
    (tmp_path / "details").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/results.md").write_text(RESULTS_MD)
    monkeypatch.setattr(report, "DETAILS_DIR", tmp_path / "details")
    monkeypatch.setattr(report, "RESULTS_MD", tmp_path / "docs/results.md")
    monkeypatch.setattr(report, "REPORT_PATH", tmp_path / "results/latest_report.json")
    return tmp_path


def write_details(repo: Path, name: str = RUN_NAME, details: dict = DETAILS) -> Path:
    path = repo / "details" / f"{name}.json"
    path.write_text(json.dumps(details))
    return path


# 1. The questions section comes from the details file.
def test_US_6_T_3_questions_section_from_a_details_file(repo: Path) -> None:
    questions = report.load_question_run(write_details(repo))

    assert questions == {
        "model": "claude-haiku-5-5",
        "set": "questions_v1",
        "total": 30,
        "correct": 24,
        "by_answer_type": {
            "count": {"total": 12, "correct": 11},
            "list": {"total": 7, "correct": 5},
            "time": {"total": 6, "correct": 4},
            "yes_no": {"total": 5, "correct": 4},
        },
    }


def test_US_6_T_3_question_set_and_model_fallbacks(repo: Path) -> None:
    no_models = {**DETAILS, "outcomes": [{"id": "q1", "model": ""}]}
    two_models = {
        **DETAILS,
        "outcomes": [{"model": "claude-haiku-5-5"}, {"model": "claude-haiku-4-5"}],
    }

    odd_name = report.load_question_run(write_details(repo, "my-run", no_models))
    mixed = report.load_question_run(
        write_details(
            repo,
            "eval-questions_v2-claude-haiku-4-5+claude-haiku-5-5-2026-11-18",
            two_models,
        )
    )

    assert (odd_name["model"], odd_name["set"]) == ("unknown-model", "my-run")
    assert (mixed["model"], mixed["set"]) == (
        "claude-haiku-4-5+claude-haiku-5-5",
        "questions_v2",
    )


# 2. Without --run, the most recently modified details file is used.
def test_US_6_T_3_latest_details_file_is_used_without_run(repo: Path) -> None:
    older = write_details(repo, "eval-questions_v1-claude-haiku-5-5-2026-11-19")
    newer = write_details(
        repo, RUN_NAME, {**DETAILS, "summary": {**DETAILS["summary"], "correct": 27}}
    )
    write_details(repo, "not-a-run")  # doesn't start with eval-: ignored
    (repo / "details/not-a-run.json").touch()
    now = datetime.now().timestamp()
    os.utime(older, (now - 60, now - 60))
    os.utime(newer, (now, now))
    os.utime(repo / "details/not-a-run.json", (now + 60, now + 60))

    report.main([], now=NOW)

    written = json.loads(report.REPORT_PATH.read_text())
    assert report.latest_details(repo / "details") == newer
    assert written["questions"]["correct"] == 27


# 3. Detector scores come from the named runs; the last row for a run wins.
def test_US_6_T_3_detector_scores_from_results_md(repo: Path) -> None:
    lookup = report.load_detector("lookup-rule", report.RESULTS_MD)
    deeplog = report.load_detector("deeplog", report.RESULTS_MD)

    assert lookup == {"model": "lookup-rule", "splits": LOOKUP_SPLITS}
    assert deeplog == {
        "model": "deeplog",
        "splits": {
            "hdfs_v1": {"precision": 0.883, "recall": 0.912, "f1": 0.897},
            # The 2026-11-13 rerun, not the earlier row for the same run name.
            "hdfs_v2": {"precision": 0.726, "recall": 0.996, "f1": 0.840},
        },
    }


def test_US_6_T_3_detector_option_switches_to_deeplog(repo: Path) -> None:
    write_details(repo)

    report.main(["--detector", "deeplog"], now=NOW)

    written = json.loads(report.REPORT_PATH.read_text())
    assert written["detector"]["model"] == "deeplog"
    assert written["detector"]["splits"]["hdfs_v1"]["f1"] == 0.897


# 4. The report file has exactly the agreed format.
def test_US_6_T_3_report_file_has_the_agreed_format(repo: Path) -> None:
    write_details(repo)

    report.main([], now=NOW)

    text = report.REPORT_PATH.read_text()
    assert text.endswith("}\n")
    assert text.startswith('{\n  "generated_at": "2026-11-18T21:00:05Z",\n')
    assert json.loads(text) == {
        "generated_at": "2026-11-18T21:00:05Z",
        "questions": report.load_question_run(write_details(repo)),
        "detector": {"model": "lookup-rule", "splits": LOOKUP_SPLITS},
    }
    assert list(json.loads(text)) == ["generated_at", "questions", "detector"]


def test_US_6_T_3_generated_at_is_utc(repo: Path) -> None:
    pacific = datetime(2026, 11, 18, 13, 0, 5, tzinfo=timezone(timedelta(hours=-8)))

    built = report.build_report({}, {}, pacific)

    assert built["generated_at"] == "2026-11-18T21:00:05Z"


# 5. One printed row for questions and one per detector split.
def test_US_6_T_3_prints_one_table(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_details(repo)

    report.main([], now=NOW)

    table = capsys.readouterr().out.split("\n\n")[0]
    assert table == (
        "System               Model             Data           Score\n"
        "Question answering   claude-haiku-5-5  questions_v1   24/30 (80.0%)\n"
        "Anomaly detection    lookup-rule       hdfs_v1        F1 0.990 (P 0.995, R 0.985)\n"
        "Anomaly detection    lookup-rule       hdfs_v2        F1 0.978 (P 0.956, R 1.000)"
    )


# 6. Only the two current-models rows change, and a rerun changes nothing more.
def test_US_6_T_3_fills_only_the_current_models_rows(repo: Path) -> None:
    write_details(repo)

    report.main([], now=NOW)
    after_first = report.RESULTS_MD.read_text()
    report.main([], now=NOW + timedelta(hours=1))

    expected = RESULTS_MD.replace(
        "| Anomaly detection | — | — | — | Catches the most anomalies (#62) |",
        "| Anomaly detection | spike17-unseen-vector, spike17-unseen-vector-v2 "
        "| hdfs_v1, hdfs_v2 | F1 0.990 / 0.978 | Catches the most anomalies (#62) |",
    ).replace(
        "| Question answering | — | — | — | — |",
        f"| Question answering | {RUN_NAME} | questions_v1 | 24/30 (80.0%) | — |",
    )
    assert after_first == expected
    assert report.RESULTS_MD.read_text() == after_first


# 7. No question run: exit 1 with a message, write nothing.
def test_US_6_T_3_no_question_run_exits_1_and_writes_nothing(repo: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        report.main([], now=NOW)

    assert stopped.value.code == "No question run yet: run python -m eval.run first."
    assert not report.REPORT_PATH.exists()
    assert report.RESULTS_MD.read_text() == RESULTS_MD


def test_US_6_T_3_missing_run_file_exits_1(repo: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        report.main(["--run", str(repo / "details/nope.json")], now=NOW)

    assert stopped.value.code == report.NO_RUN
    assert not report.REPORT_PATH.exists()


# 8. A detector run missing from docs/results.md: exit 1, write nothing.
def test_US_6_T_3_missing_detector_run_exits_1_and_writes_nothing(
    repo: Path,
) -> None:
    write_details(repo)
    without_v2 = "\n".join(
        line
        for line in RESULTS_MD.splitlines()
        if "spike17-unseen-vector-v2" not in line
    )
    report.RESULTS_MD.write_text(without_v2 + "\n")

    with pytest.raises(SystemExit) as stopped:
        report.main([], now=NOW)

    assert stopped.value.code == (
        "docs/results.md has no row for spike17-unseen-vector-v2."
    )
    assert not report.REPORT_PATH.exists()
    assert report.RESULTS_MD.read_text() == without_v2 + "\n"


# 9. No network connections, so the report is free to run.
def test_US_6_T_3_makes_no_network_connections(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("eval.report tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    write_details(repo)

    report.main([], now=NOW)

    assert report.REPORT_PATH.exists()
