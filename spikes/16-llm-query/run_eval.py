"""Run the 5 spike questions on each model, execute the queries, and grade them.

Correct answers are computed straight from the parsed log file in Python, never
through OpenSearch, so a wrong query can't make its own answer look right.

Needs: OpenSearch with the sample indexed as file_id "spike16" (see FINDINGS.md),
and ANTHROPIC_API_KEY in the repo-root .env.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from opensearchpy import OpenSearch, OpenSearchException

from ask import Attempt, ask, guarded_body, read_answer

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE = REPO_ROOT / "data/processed/hdfs_spike16_100k.log"
FILE_ID = "spike16"
MODELS = ["claude-haiku-4-5", "claude-haiku-5-5"]
RESULTS = Path(__file__).resolve().parent / "results.json"

BLOCK = "blk_2422919360811368763"
HALF_HOUR = (datetime(2008, 11, 10, 3, 0, 0), datetime(2008, 11, 10, 3, 30, 0))

# (question, what it tests, answer from the parsed lines)
QUESTIONS: list[tuple[str, str, Callable[[list[Any]], Any]]] = [
    (
        "How many warnings are in this log?",
        "level filter, count",
        lambda lines: sum(line.level == "WARN" for line in lines),
    ),
    (
        "How many warnings were logged between 3:00 and 3:30 am?",
        "level + time range, count",
        lambda lines: sum(
            line.level == "WARN" and HALF_HOUR[0] <= line.timestamp <= HALF_HOUR[1]
            for line in lines
        ),
    ),
    (
        f"Show me every log line about block {BLOCK}.",
        "keyword field, list lines",
        lambda lines: sorted(line.line_no for line in lines if BLOCK in line.block_ids),
    ),
    (
        "Which component logged the most warnings?",
        "aggregation",
        lambda lines: Counter(
            line.component for line in lines if line.level == "WARN"
        ).most_common(1)[0][0],
    ),
    (
        "How many times did deleting a block fail because the block wasn't found?",
        "paraphrased full-text search, count",
        lambda lines: sum(
            "Unexpected error trying to delete block" in (line.message or "")
            for line in lines
        ),
    ),
]


def load_lines() -> list[Any]:
    """Parse the sample with the app's own parser."""
    sys.path.insert(0, str(REPO_ROOT / "backend"))
    from app.parsing import parse_line

    with SAMPLE.open(encoding="utf-8") as log_file:
        return [parse_line(line, number) for number, line in enumerate(log_file, start=1)]


def file_context(lines: list[Any]) -> str:
    """What the app knows about the file before asking: its time range."""
    stamps = [line.timestamp for line in lines if line.timestamp]
    return (
        f"The file has {len(lines):,} lines from {min(stamps).isoformat()} "
        f"to {max(stamps).isoformat()} UTC."
    )


def grade(attempt: Attempt, expected: Any, search: Callable[[dict], dict]) -> dict:
    """Run the generated query and compare with the expected answer."""
    record: dict[str, Any] = asdict(attempt)
    record["generated"] = attempt.generated.model_dump() if attempt.generated else None
    record["expected"] = expected
    if attempt.generated is None:
        return {**record, "correct": False, "why": attempt.error}
    try:
        body = guarded_body(attempt.generated.query_json, FILE_ID)
        record["executed_body"] = body
        got = read_answer(attempt.generated.answer_type, search(body))
    except (ValueError, TypeError, KeyError, RuntimeError, OpenSearchException) as exc:
        # An invalid or failing query counts as a wrong answer, with its reason.
        return {**record, "correct": False, "why": f"{type(exc).__name__}: {exc}"[:300]}
    record["got"] = got
    correct = got == expected
    why = "" if correct else f"expected {_short(expected)}, got {_short(got)}"
    return {**record, "correct": correct, "why": why}


def _short(value: Any) -> str:
    if isinstance(value, list):
        return f"{len(value)} lines"
    return repr(value)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", default=MODELS)
    args = parser.parse_args()

    import anthropic
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
    client = anthropic.Anthropic()
    opensearch = OpenSearch(hosts=["http://localhost:9200"], timeout=60)

    lines = load_lines()
    context = file_context(lines)
    expected = [truth(lines) for _, _, truth in QUESTIONS]

    records = []
    for model in args.models:
        for (question, tests, _), answer in zip(QUESTIONS, expected, strict=True):
            attempt = ask(client, model, question, context)
            record = grade(attempt, answer, lambda body: opensearch.search(index="logs", body=body))
            record["tests"] = tests
            records.append(record)
            mark = "PASS" if record["correct"] else "FAIL"
            print(f"{mark}  {model:<18} {question[:60]:<60} {record['why']}")

    print()
    for model in args.models:
        mine = [r for r in records if r["model"] == model]
        right = sum(r["correct"] for r in mine)
        cost = sum(r["cost_usd"] for r in mine) / len(mine)
        seconds = sum(r["seconds"] for r in mine) / len(mine)
        print(f"{model}: {right}/{len(mine)} correct, ${cost:.5f} and {seconds:.1f}s per question")

    RESULTS.write_text(json.dumps({"context": context, "records": records}, indent=2, default=str) + "\n")


if __name__ == "__main__":
    main()
