"""Show question accuracy next to the anomaly detector's F1 (US-6-T-3, #104).

    python -m eval.report [--run PATH] [--detector lookup-rule|deeplog]

Reads the latest question run written by ``python -m eval.run`` and the
detector's test scores on hdfs_v1 and hdfs_v2 from docs/results.md, prints them
in one table, fills in the "Current models used by the app" table in
docs/results.md and writes eval/results/latest_report.json for the Accuracy
page (US-6-T-4). Makes no API calls, so it's free to run.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DETAILS_DIR = REPO_ROOT / "data/processed/eval"
RESULTS_MD = REPO_ROOT / "docs/results.md"
REPORT_PATH = REPO_ROOT / "eval/results/latest_report.json"

# Which rows of docs/results.md hold each detector's test scores, per split.
DETECTORS = {
    "lookup-rule": {
        "hdfs_v1": "spike17-unseen-vector",
        "hdfs_v2": "spike17-unseen-vector-v2",
    },
    "deeplog": {"hdfs_v1": "deeplog-hdfs-v1", "hdfs_v2": "deeplog-hdfs-v2"},
}
DEFAULT_DETECTOR = "lookup-rule"  # what the app's scoring uses (#62)

NO_RUN = "No question run yet: run python -m eval.run first."
DETECTOR_TABLE_HEADER = "| Date | Run name | Who | Dataset / split |"
CURRENT_TABLE_HEADER = "| Task | Run | Split | Test score | Chosen because |"
DETAILS_NAME = re.compile(r"eval-(?P<rest>.+)-\d{4}-\d{2}-\d{2}")


class ReportError(Exception):
    """A missing input; the message says what to do."""


# --- Inputs ----------------------------------------------------------------------


def latest_details(folder: Path = DETAILS_DIR) -> Path:
    """The most recently modified details file written by eval.run."""
    files = sorted(folder.glob("eval-*.json"), key=lambda path: path.stat().st_mtime)
    if not files:
        raise ReportError(NO_RUN)
    return files[-1]


def load_question_run(path: Path) -> dict[str, Any]:
    """The report's ``questions`` section from one eval.run details file."""
    details = json.loads(path.read_text())
    summary = details["summary"]
    models = sorted({o["model"] for o in details.get("outcomes", []) if o.get("model")})
    model = "+".join(models) or "unknown-model"
    by_type = {}
    for answer_type, score in summary["by_type"].items():
        correct, total = (int(n) for n in score.split("/"))
        by_type[answer_type] = {"total": total, "correct": correct}
    return {
        "model": model,
        "set": _question_set(path, model),
        "total": int(summary["total"]),
        "correct": int(summary["correct"]),
        "by_answer_type": by_type,
    }


def _question_set(path: Path, model: str) -> str:
    """``questions_v1`` from ``eval-questions_v1-<model>-<date>.json``, else the stem."""
    match = DETAILS_NAME.fullmatch(path.stem)
    if match and match["rest"].endswith(f"-{model}"):
        return match["rest"][: -len(f"-{model}")]
    return path.stem


def _table_rows(lines: list[str], header: str) -> tuple[int, int]:
    """Start and end (exclusive) of the data rows of the table with this header."""
    start = next((i for i, line in enumerate(lines) if line.startswith(header)), None)
    if start is None:
        raise ReportError(f"docs/results.md has no table starting {header!r}.")
    end = start + 2  # header and separator
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    return start + 2, end


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def load_detector(name: str, results_md: Path = RESULTS_MD) -> dict[str, Any]:
    """The report's ``detector`` section: test scores per split from docs/results.md."""
    lines = results_md.read_text().splitlines()
    first, end = _table_rows(lines, DETECTOR_TABLE_HEADER)
    header = _cells(lines[first - 2])
    column = {title: i for i, title in enumerate(header)}
    rows = {}
    for row in lines[first:end]:
        cells = _cells(row)
        rows[cells[column["Run name"]]] = cells  # a later row for a run wins
    splits = {}
    for split, run_name in DETECTORS[name].items():
        if run_name not in rows:
            raise ReportError(f"docs/results.md has no row for {run_name}.")
        cells = rows[run_name]
        splits[split] = {
            key: float(cells[column[title]])
            for key, title in (
                ("precision", "Precision"),
                ("recall", "Recall"),
                ("f1", "F1"),
            )
        }
    return {"model": name, "splits": splits}


# --- Outputs ---------------------------------------------------------------------


def build_report(
    questions: dict[str, Any], detector: dict[str, Any], now: datetime
) -> dict[str, Any]:
    """The agreed report format (AGENTS.md, US-6-T-4)."""
    generated_at = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"generated_at": generated_at, "questions": questions, "detector": detector}


def _question_score(questions: dict[str, Any]) -> str:
    total, correct = questions["total"], questions["correct"]
    share = correct / total * 100 if total else 0.0
    return f"{correct}/{total} ({share:.1f}%)"


def format_table(report: dict[str, Any]) -> str:
    """One row for question answering and one per detector split."""
    questions, detector = report["questions"], report["detector"]
    rows = [("System", "Model", "Data", "Score")]
    rows.append(
        (
            "Question answering",
            questions["model"],
            questions["set"],
            _question_score(questions),
        )
    )
    for split, score in detector["splits"].items():
        rows.append(
            (
                "Anomaly detection",
                detector["model"],
                split,
                f"F1 {score['f1']:.3f} (P {score['precision']:.3f}, "
                f"R {score['recall']:.3f})",
            )
        )
    widths = [
        max(minimum, max(len(row[i]) for row in rows) + 2)
        for i, minimum in enumerate((21, 18, 15))
    ]
    return "\n".join(
        "".join(cell.ljust(width) for cell, width in zip(row, widths)) + row[3]
        for row in rows
    )


def update_current_models(
    report: dict[str, Any], run_stem: str, results_md: Path = RESULTS_MD
) -> None:
    """Fill in the two rows of the current-models table; keep "Chosen because"."""
    lines = results_md.read_text().splitlines()
    first, end = _table_rows(lines, CURRENT_TABLE_HEADER)
    detector = report["detector"]
    run_names = DETECTORS[detector["model"]]
    f1 = " / ".join(f"{s['f1']:.3f}" for s in detector["splits"].values())
    new_cells = {
        "Anomaly detection": [
            ", ".join(run_names[split] for split in detector["splits"]),
            ", ".join(detector["splits"]),
            f"F1 {f1}",
        ],
        "Question answering": [
            run_stem,
            report["questions"]["set"],
            _question_score(report["questions"]),
        ],
    }
    for i in range(first, end):
        cells = _cells(lines[i])
        if cells[0] in new_cells:
            cells[1:4] = new_cells[cells[0]]
            lines[i] = "| " + " | ".join(cells) + " |"
    results_md.write_text("\n".join(lines) + "\n")


# --- Command line ----------------------------------------------------------------


def main(argv: list[str] | None = None, now: datetime | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--run", type=Path, help="an eval.run details file")
    parser.add_argument(
        "--detector", choices=sorted(DETECTORS), default=DEFAULT_DETECTOR
    )
    args = parser.parse_args(argv)

    try:
        run_path = args.run or latest_details(DETAILS_DIR)
        if not run_path.is_file():
            raise ReportError(NO_RUN)
        questions = load_question_run(run_path)
        detector = load_detector(args.detector, RESULTS_MD)
    except ReportError as error:
        raise SystemExit(str(error)) from None  # exit status 1, nothing written

    report = build_report(questions, detector, now or datetime.now(UTC))
    print(format_table(report))
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n")
    update_current_models(report, run_path.stem, RESULTS_MD)
    print(f"\nwrote {REPORT_PATH}\nupdated {RESULTS_MD}")


if __name__ == "__main__":
    main()
