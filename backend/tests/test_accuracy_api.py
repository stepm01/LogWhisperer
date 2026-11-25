"""GET /api/accuracy serves the latest accuracy report (US-6-T-6)."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.accuracy import DEFAULT_REPORT_PATH, get_accuracy_report
from app.main import app

REPORT = {
    "generated_at": "2026-11-22T18:00:00Z",
    "questions": {
        "model": "claude-haiku-5-5",
        "set": "questions_v1",
        "total": 30,
        "correct": 24,
        "by_answer_type": {"count": {"total": 12, "correct": 11}},
    },
    "detector": {
        "model": "lookup-rule",
        "splits": {
            "hdfs_v1": {"precision": 0.995, "recall": 0.985, "f1": 0.990},
            "hdfs_v2": {"precision": 0.956, "recall": 1.000, "f1": 0.978},
        },
    },
}


@pytest.fixture
def report_path(tmp_path: Path) -> Iterator[Path]:
    """Point the endpoint at a temporary report file (not created yet)."""
    path = tmp_path / "latest_report.json"
    app.dependency_overrides[get_accuracy_report] = lambda: path
    yield path
    app.dependency_overrides.pop(get_accuracy_report, None)


client = TestClient(app)


def test_US_6_T_6_existing_report_is_returned_unchanged(report_path: Path) -> None:
    report_path.write_text(json.dumps(REPORT), encoding="utf-8")

    response = client.get("/api/accuracy")

    assert response.status_code == 200
    assert response.json() == REPORT


def test_US_6_T_6_extra_report_fields_are_kept(report_path: Path) -> None:
    report = {**REPORT, "note": "added later"}
    report_path.write_text(json.dumps(report), encoding="utf-8")

    assert client.get("/api/accuracy").json() == report


def test_US_6_T_6_missing_report_is_404(report_path: Path) -> None:
    response = client.get("/api/accuracy")

    assert response.status_code == 404
    assert response.json() == {"detail": "No accuracy report yet."}


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        "[]",
        json.dumps({"generated_at": "2026-11-22T18:00:00Z", "questions": {}}),
        json.dumps({"detector": {}}),
        b"\xff\xfe".decode("latin-1"),
    ],
)
def test_US_6_T_6_unreadable_report_is_500(report_path: Path, content: str) -> None:
    report_path.write_text(content, encoding="latin-1")

    response = client.get("/api/accuracy")

    assert response.status_code == 500
    assert response.json() == {"detail": "The accuracy report can't be read."}


def broken(path: str, value: object) -> dict:
    """REPORT with the value at a dotted path replaced (or removed for DELETE)."""
    report = json.loads(json.dumps(REPORT))
    *parents, last = path.split(".")
    node = report
    for part in parents:
        node = node[part]
    if value is DELETE:
        del node[last]
    else:
        node[last] = value
    return report


DELETE = object()


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("questions", None),  # the case from review: {"questions": null, "detector": {}}
        ("detector", {}),
        ("generated_at", None),
        ("questions.by_answer_type", None),
        ("questions.by_answer_type", []),
        ("questions.by_answer_type.count", None),
        ("questions.by_answer_type.count.correct", "11"),
        ("questions.total", DELETE),
        ("questions.correct", -1),
        ("questions.total", True),
        ("questions.model", None),
        ("questions.set", DELETE),
        ("detector.model", 3),
        ("detector.splits", None),
        ("detector.splits.hdfs_v1", "0.99"),
        ("detector.splits.hdfs_v1.f1", DELETE),
        ("detector.splits.hdfs_v2.precision", "0.956"),
    ],
)
def test_US_6_T_6_malformed_nested_sections_are_500(
    report_path: Path, path: str, value: object
) -> None:
    report_path.write_text(json.dumps(broken(path, value)), encoding="utf-8")

    response = client.get("/api/accuracy")

    assert response.status_code == 500
    assert response.json() == {"detail": "The accuracy report can't be read."}


def test_US_6_T_6_whole_number_scores_and_empty_sections_are_valid(
    report_path: Path,
) -> None:
    report = broken("detector.splits.hdfs_v2.recall", 1)
    report["questions"]["by_answer_type"] = {}
    report_path.write_text(json.dumps(report), encoding="utf-8")

    response = client.get("/api/accuracy")

    assert response.status_code == 200
    assert response.json() == report


def test_US_6_T_6_report_path_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("ACCURACY_REPORT_PATH", raising=False)
    assert get_accuracy_report() == DEFAULT_REPORT_PATH
    assert DEFAULT_REPORT_PATH.parts[-3:] == ("eval", "results", "latest_report.json")

    monkeypatch.setenv("ACCURACY_REPORT_PATH", str(tmp_path / "report.json"))
    assert get_accuracy_report() == tmp_path / "report.json"
