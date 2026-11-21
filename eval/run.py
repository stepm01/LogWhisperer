"""Score the question box on the evaluation set.

    python -m eval.run --questions eval/questions_v1.jsonl

Uploads the fixed demo sample (or uses ``--file-id``), sends every question to
``POST /api/ask``, checks each answer against the verified one by answer type
(see eval/scoring.py), and prints accuracy, average time per answer and total
cost. ``--record "what changed"`` also adds a row to docs/results.md.

``--direct`` answers in this process instead, with the backend functions the
ask endpoint uses (get_file_context, generate_query, generate_answer), so it
needs OpenSearch and ANTHROPIC_API_KEY but no running backend (US-4-T-5).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from eval.scoring import is_correct
from eval.verify import (
    DEFAULT_QUESTIONS,
    DEFAULT_SAMPLE,
    EXPECTED_SAMPLE_SHA256,
    REPO_ROOT,
    load_questions,
    sample_sha256,
)

RESULTS_MD = REPO_ROOT / "docs/results.md"
REPORTS_DIR = REPO_ROOT / "data/processed/eval"
QA_TABLE_HEADER = "| Date | Run name | Who | Model | What changed | Accuracy |"

# USD per million tokens (input, output), from spikes/16-llm-query/ask.py
# (Anthropic's price list on 2026-10-23). Add a model here before evaluating it.
PRICES = {
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

Asker = Callable[[str], dict[str, Any]]
NO_KEY = "--direct needs ANTHROPIC_API_KEY (see eval/README.md)."
MODELS = ("api", "ours")
DIRECT_IS_API_ONLY = (
    "--direct answers with the API model only; "
    "run --model ours through /api/ask (#152)."
)


def _use_backend() -> None:
    """Make backend/app importable, as training/hdfs.py does."""
    if str(REPO_ROOT / "backend") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "backend"))


@dataclass
class Outcome:
    """One question's result."""

    id: str
    answer_type: str
    expected: Any
    status: str
    answer: str
    read_as: Any
    correct: bool
    seconds: float
    cost_usd: float | None
    model: str


def question_cost(response: dict[str, Any]) -> float | None:
    """Cost of one answer from its token counts, or None if the response has none.

    Reads ``usage: {"input_tokens", "output_tokens"}``, which /api/ask (#69) and
    --direct both return.
    """
    usage = response.get("usage")
    prices = PRICES.get(response.get("model", ""))
    if not usage or not prices:
        return None
    return (
        usage["input_tokens"] * prices[0] + usage["output_tokens"] * prices[1]
    ) / 1_000_000


def evaluate(
    questions: list[dict[str, Any]], ask: Asker, clock=time.perf_counter
) -> list[Outcome]:
    """Ask every question and score the answer. Errors count as wrong answers."""
    outcomes = []
    for question in questions:
        started = clock()
        try:
            response = ask(question["question"])
            status, answer = response.get("status", "?"), response.get("answer") or ""
        except Exception as error:  # noqa: BLE001 - one failure shouldn't stop the run
            response, status, answer = {}, "error", f"{type(error).__name__}: {error}"
        seconds = clock() - started
        correct, read_as = (False, None)
        if status == "answered":
            correct, read_as = is_correct(
                question["answer_type"],
                question["expected"],
                answer,
                question["question"],
            )
        outcomes.append(
            Outcome(
                id=question["id"],
                answer_type=question["answer_type"],
                expected=question["expected"],
                status=status,
                answer=answer,
                read_as=read_as,
                correct=correct,
                seconds=seconds,
                cost_usd=question_cost(response),
                model=response.get("model", ""),
            )
        )
    return outcomes


@dataclass
class Summary:
    correct: int
    total: int
    avg_seconds: float
    total_cost_usd: float | None
    by_type: dict[str, str]
    by_status: dict[str, int]

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0


def summarize(outcomes: list[Outcome]) -> Summary:
    costs = [o.cost_usd for o in outcomes]
    by_type: dict[str, list[int]] = {}
    by_status: dict[str, int] = {}
    for o in outcomes:
        right, total = by_type.setdefault(o.answer_type, [0, 0])
        by_type[o.answer_type] = [right + o.correct, total + 1]
        by_status[o.status] = by_status.get(o.status, 0) + 1
    return Summary(
        correct=sum(o.correct for o in outcomes),
        total=len(outcomes),
        avg_seconds=sum(o.seconds for o in outcomes) / len(outcomes)
        if outcomes
        else 0.0,
        total_cost_usd=None if not costs or None in costs else sum(costs),
        by_type={
            kind: f"{right}/{total}" for kind, (right, total) in sorted(by_type.items())
        },
        by_status=dict(sorted(by_status.items())),
    )


def describe_miss(outcome: Outcome) -> str:
    """What was wrong, short enough to scan: lists show only what's missing or extra."""
    if outcome.answer_type == "list" and outcome.read_as is not None:
        missing = sorted(set(outcome.expected) - set(outcome.read_as))
        extra = sorted(set(outcome.read_as) - set(outcome.expected))
        return f"missing {json.dumps(missing)}, extra {json.dumps(extra)}"
    return (
        f"expected {json.dumps(outcome.expected)}, read {json.dumps(outcome.read_as)}"
    )


def results_row(
    summary: Summary,
    *,
    run_name: str,
    who: str,
    model: str,
    what_changed: str,
    today: date,
) -> str:
    """A row for the question-answering table in docs/results.md."""
    cost = (
        "unknown"
        if summary.total_cost_usd is None
        else f"${summary.total_cost_usd / summary.total * 100:.3f}"
    )
    return (
        f"| {today.isoformat()} | {run_name} | {who} | `{model}` | {what_changed} | "
        f"{summary.correct}/{summary.total} ({summary.accuracy:.0%}) | {summary.avg_seconds:.1f} s | {cost} | — | — |"
    )


def add_results_row(row: str, path: Path = RESULTS_MD) -> None:
    """Append the row at the end of the question-answering table."""
    lines = path.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(QA_TABLE_HEADER))
    end = start + 2  # header and separator
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    lines.insert(end, row)
    path.write_text("\n".join(lines) + "\n")


# --- The live API --------------------------------------------------------------


def _post_json(url: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = json.loads(error.read() or b"{}").get("detail", error.reason)
        raise RuntimeError(f"HTTP {error.code}: {detail}") from None


def upload_sample(api: str, sample: Path, timeout: float = 300) -> str:
    """Upload the demo sample through POST /api/logs/upload and return its file_id."""
    boundary = uuid.uuid4().hex
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{sample.name}"\r\n'
            "Content-Type: text/plain\r\n\r\n"
        ).encode()
        + sample.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = urllib.request.Request(
        f"{api}/api/logs/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)["file_id"]


def api_asker(
    api: str, file_id: str, timeout: float = 120, model: str = "api"
) -> Asker:
    """Ask through POST /api/ask. ``model`` is the field #152 adds; "api" today."""
    return lambda question: _post_json(
        f"{api}/api/ask",
        {"file_id": file_id, "question": question, "model": model},
        timeout,
    )


# --- In-process answering (--direct) -------------------------------------------


def index_sample(
    sample: Path, indexer: Callable[[str, list], int] | None = None
) -> str:
    """Parse and index the sample as POST /api/logs/upload does; return its file_id.

    Lines are numbered from 1 and decoded as UTF-8 with replacement, like the
    upload endpoint. ``indexer`` defaults to the backend's ``index_lines``.
    """
    _use_backend()
    from app.parsing import parse_line

    if indexer is None:
        from app.search import index_lines as indexer
    with sample.open("rb") as lines:
        parsed = [
            parse_line(raw.decode("utf-8", errors="replace"), line_no)
            for line_no, raw in enumerate(lines, start=1)
        ]
    file_id = uuid.uuid4().hex
    indexer(file_id, parsed)
    return file_id


def direct_asker(
    file_id: str,
    llm_client: Any,
    *,
    context_reader: Callable[[str], Any] | None = None,
    query_writer: Callable[..., Any] | None = None,
    answerer: Callable[..., Any] | None = None,
) -> Asker:
    """Answer questions with the functions /api/ask calls, in this process.

    The defaults are the backend's get_file_context, generate_query and
    generate_answer; tests pass fakes. The file context is read once, on the
    first question. Returns the response shape ``evaluate`` reads, with the
    answer's token counts (query step included) under ``usage``.
    """
    if None in (context_reader, query_writer, answerer):
        _use_backend()
        from app.ask import generate_answer, generate_query, get_file_context

        context_reader = context_reader or get_file_context
        query_writer = query_writer or generate_query
        answerer = answerer or generate_answer
    context: list[Any] = []

    def ask(question: str) -> dict[str, Any]:
        if not context:
            context.append(context_reader(file_id))
        query = query_writer(question, file_id, context[0], llm_client)
        answer = answerer(question, file_id, query, llm_client)
        return {
            "status": answer.status,
            "answer": answer.answer,
            "model": answer.model,
            "usage": {
                "input_tokens": answer.input_tokens,
                "output_tokens": answer.output_tokens,
            },
        }

    return ask


def default_llm_client() -> Any:
    """The backend's Anthropic client (reads ANTHROPIC_API_KEY)."""
    _use_backend()
    from app.ask import get_llm_client

    return get_llm_client()


# --- Command line --------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument(
        "--api", default="http://localhost:8000", help="backend base URL"
    )
    parser.add_argument("--file-id", help="an already uploaded copy of the demo sample")
    parser.add_argument(
        "--direct",
        action="store_true",
        help="answer in this process with the backend functions, without /api/ask",
    )
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument(
        "--model",
        choices=MODELS,
        default="api",
        help="which question model /api/ask should use (#152); default api",
    )
    parser.add_argument(
        "--record", metavar="WHAT_CHANGED", help="add a row to docs/results.md"
    )
    parser.add_argument(
        "--who",
        default="",
        help="your GitHub handle for the results row, e.g. @stanleys12",
    )
    args = parser.parse_args(argv)
    if args.record and not args.who:
        parser.error("--record needs --who")

    if args.direct and args.model == "ours":
        raise SystemExit(DIRECT_IS_API_ONLY)
    if args.direct and not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit(NO_KEY)

    questions = load_questions(args.questions)
    file_id = args.file_id
    if not file_id:
        if sample_sha256(args.sample) != EXPECTED_SAMPLE_SHA256:
            raise SystemExit(
                f"{args.sample} isn't the fixed demo sample; see eval/README.md."
            )
        if args.direct:
            file_id = index_sample(args.sample)
            print(f"indexed {args.sample.name}: file_id {file_id}")
        else:
            file_id = upload_sample(args.api, args.sample)
            print(f"uploaded {args.sample.name}: file_id {file_id}")

    asker = (
        direct_asker(file_id, default_llm_client())
        if args.direct
        else api_asker(args.api, file_id, model=args.model)
    )
    outcomes = evaluate(questions, asker)
    summary = summarize(outcomes)
    models = sorted({o.model for o in outcomes if o.model})
    model = "+".join(models) or "unknown-model"

    for o in outcomes:
        if not o.correct:
            print(
                f"✗ {o.id} [{o.answer_type}] {describe_miss(o)} ({o.status}): {o.answer[:160]}"
            )
    cost = (
        "unknown (no token counts in the response)"
        if summary.total_cost_usd is None
        else f"${summary.total_cost_usd:.4f}"
    )
    print(
        f"\naccuracy {summary.correct}/{summary.total} ({summary.accuracy:.0%})  by type {summary.by_type}"
    )
    print(f"statuses {summary.by_status}")
    print(f"average time per answer {summary.avg_seconds:.1f} s  total cost {cost}")

    run_name = f"eval-{args.questions.stem}-{model}"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report = REPORTS_DIR / f"{run_name}-{date.today().isoformat()}.json"
    report.write_text(
        json.dumps(
            {
                "run": {
                    "requested_model": args.model,
                    "questions": args.questions.stem,
                    "file_id": file_id,
                },
                "summary": asdict(summary),
                "outcomes": [asdict(o) for o in outcomes],
            },
            indent=2,
        )
    )
    print(f"details: {report}")
    if args.record:
        row = results_row(
            summary,
            run_name=run_name,
            who=args.who,
            model=model,
            what_changed=args.record,
            today=date.today(),
        )
        add_results_row(row)
        print(f"added to {RESULTS_MD.relative_to(REPO_ROOT)}:\n{row}")


if __name__ == "__main__":
    main()
