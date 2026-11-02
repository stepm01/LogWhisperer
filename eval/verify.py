"""Recompute and verify the exact answers in ``questions_v1.jsonl``.

This is deliberately independent of OpenSearch and the question-answering model.
It scans the fixed demo sample directly, so the evaluation set is not grading a
model against answers produced by another model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_QUESTIONS = Path(__file__).with_name("questions_v1.jsonl")
DEFAULT_SAMPLE = REPO_ROOT / "data/samples/hdfs_demo.log"
EXPECTED_SAMPLE_SHA256 = (
    "f214240dec34a90d3c7ccc130491c8ee745c4a1bfd16a18cf147a377fb9ef2c4"
)

HDFS_LINE_PATTERN = re.compile(
    r"^(?P<date>\d{6})\s+"
    r"(?P<time>\d{6})\s+"
    r"(?P<pid>\d+)\s+"
    r"(?P<level>[A-Za-z]+)\s+"
    r"(?P<component>[^:\s]+):(?:[ \t](?P<message>.*))?$"
)
BLOCK_ID_PATTERN = re.compile(r"blk_-?\d+")


@dataclass(frozen=True)
class LogRecord:
    """Fields needed to verify the evaluation answers."""

    timestamp: datetime
    pid: int
    level: str
    component: str
    message: str
    block_ids: tuple[str, ...]


def sample_sha256(path: Path) -> str:
    """Return the SHA-256 digest of a sample file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_records(path: Path) -> list[LogRecord]:
    """Parse every HDFS line needed by the independent verifier."""
    records: list[LogRecord] = []
    with path.open(encoding="utf-8", newline="") as file:
        for line_no, raw in enumerate(file, start=1):
            match = HDFS_LINE_PATTERN.fullmatch(raw.rstrip("\r\n"))
            if match is None:
                raise ValueError(f"Could not parse {path} line {line_no}.")
            message = match["message"] or ""
            records.append(
                LogRecord(
                    timestamp=datetime.strptime(
                        match["date"] + match["time"], "%y%m%d%H%M%S"
                    ),
                    pid=int(match["pid"]),
                    level=match["level"].upper(),
                    component=match["component"],
                    message=message,
                    block_ids=tuple(BLOCK_ID_PATTERN.findall(message)),
                )
            )
    return records


def load_questions(path: Path = DEFAULT_QUESTIONS) -> list[dict[str, Any]]:
    """Load the JSONL evaluation records."""
    questions: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as file:
        for line_no, line in enumerate(file, start=1):
            try:
                questions.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON on {path} line {line_no}: {error}"
                ) from error
    return questions


def _between(records: Iterable[LogRecord], start: str, end: str) -> list[LogRecord]:
    first = datetime.fromisoformat(start)
    last = datetime.fromisoformat(end)
    return [record for record in records if first <= record.timestamp <= last]


def _maximum_keys(counts: Counter[str]) -> list[str]:
    maximum = max(counts.values())
    return sorted(key for key, count in counts.items() if count == maximum)


def _iso_timestamp(records: Iterable[LogRecord], *, latest: bool = False) -> str:
    timestamps = (record.timestamp for record in records)
    selected = max(timestamps) if latest else min(timestamps)
    return selected.isoformat()


Verifier = Callable[[list[LogRecord]], object]


def _verifiers() -> dict[str, Verifier]:
    block_504 = "blk_5049660172471227418"
    block_warn = "blk_-5139134926908153039"
    early_window = ("2008-11-09T21:00:00", "2008-11-09T21:10:00")
    warn_window = ("2008-11-09T22:00:00", "2008-11-09T23:00:00")
    not_found_window = ("2008-11-11T09:01:00", "2008-11-11T09:02:00")

    return {
        "q001": lambda rows: len(rows),
        "q002": lambda rows: sum(row.level == "INFO" for row in rows),
        "q003": lambda rows: sum(row.level == "ERROR" for row in rows),
        "q004": lambda rows: sum("Receiving block" in row.message for row in rows),
        "q005": lambda rows: sum("Received block" in row.message for row in rows),
        "q006": lambda rows: sum(
            "Verification succeeded" in row.message for row in rows
        ),
        "q007": lambda rows: sum(
            row.level == "WARN" and row.component == "dfs.FSDataset" for row in rows
        ),
        "q008": lambda rows: sum(
            row.component == "dfs.PendingReplicationBlocks$PendingReplicationMonitor"
            for row in rows
        ),
        "q009": lambda rows: sum(block_504 in row.block_ids for row in rows),
        "q010": lambda rows: len(_between(rows, *early_window)),
        "q011": lambda rows: sum(
            row.level == "WARN" for row in _between(rows, *warn_window)
        ),
        "q012": lambda rows: sorted({row.level for row in rows}),
        "q013": lambda rows: sorted({row.component for row in rows}),
        "q014": lambda rows: sorted(
            {row.component for row in rows if row.level == "WARN"}
        ),
        "q015": lambda rows: _maximum_keys(Counter(row.component for row in rows)),
        "q016": lambda rows: _maximum_keys(
            Counter(
                block_id
                for row in _between(rows, *early_window)
                for block_id in set(row.block_ids)
            )
        ),
        "q017": lambda rows: sorted(
            {
                block_id
                for row in rows
                if "timed out block" in row.message
                for block_id in row.block_ids
            }
        ),
        "q018": lambda rows: [
            str(pid)
            for pid in sorted(
                {
                    row.pid
                    for row in rows
                    if row.level == "WARN" and row.component == "dfs.FSNamesystem"
                }
            )
        ],
        "q019": lambda rows: sorted(
            {
                block_id
                for row in _between(rows, *not_found_window)
                if row.component == "dfs.FSDataset"
                and "not found" in row.message.lower()
                for block_id in row.block_ids
            }
        ),
        "q020": lambda rows: _iso_timestamp(rows),
        "q021": lambda rows: _iso_timestamp(rows, latest=True),
        "q022": lambda rows: _iso_timestamp(row for row in rows if row.level == "WARN"),
        "q023": lambda rows: _iso_timestamp(
            (row for row in rows if row.level == "WARN"), latest=True
        ),
        "q024": lambda rows: _iso_timestamp(
            row for row in rows if block_504 in row.block_ids
        ),
        "q025": lambda rows: _iso_timestamp(
            row for row in rows if "timed out block" in row.message
        ),
        "q026": lambda rows: any(row.level == "ERROR" for row in rows),
        "q027": lambda rows: any(
            row.level == "WARN" for row in _between(rows, *early_window)
        ),
        "q028": lambda rows: any(
            row.level == "WARN" and row.component == "dfs.DataBlockScanner"
            for row in rows
        ),
        "q029": lambda rows: any(
            row.level == "WARN" and block_504 in row.block_ids for row in rows
        ),
        "q030": lambda rows: any(
            row.level == "WARN" and block_warn in row.block_ids for row in rows
        ),
    }


VERIFIERS = _verifiers()


def verify(
    questions: list[dict[str, Any]], records: list[LogRecord], selected_id: str | None
) -> list[str]:
    """Return human-readable mismatches for all or one question."""
    mismatches: list[str] = []
    matched = False
    for question in questions:
        question_id = question["id"]
        if selected_id is not None and question_id != selected_id:
            continue
        matched = True
        actual = VERIFIERS[question_id](records)
        if actual != question["expected"]:
            mismatches.append(
                f"{question_id}: expected {question['expected']!r}, got {actual!r}"
            )
    if selected_id is not None and not matched:
        mismatches.append(f"Unknown question ID: {selected_id}")
    return mismatches


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--id", help="Verify one question ID instead of all 30.")
    args = parser.parse_args(argv)

    if not args.sample.exists():
        sys.exit(
            f"Missing {args.sample}. Generate it with scripts/make_demo_sample.py."
        )
    actual_digest = sample_sha256(args.sample)
    if actual_digest != EXPECTED_SAMPLE_SHA256:
        sys.exit(
            f"Wrong demo sample: SHA-256 is {actual_digest}, "
            f"expected {EXPECTED_SAMPLE_SHA256}."
        )

    questions = load_questions(args.questions)
    mismatches = verify(questions, load_records(args.sample), args.id)
    if mismatches:
        sys.exit("\n".join(mismatches))
    scope = args.id or f"all {len(questions)} questions"
    print(f"Verified {scope} against {args.sample} ({actual_digest}).")


if __name__ == "__main__":
    main()
