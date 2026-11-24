"""Score the fine-tuned question model on the validation pairs (#151, US-10-T-2).

Each prediction is checked the way #150 checks a pair: its query must pass the
app's guard and, when run on OpenSearch against the indexed demo sample, return
the pair's verified answer. Three rates are reported, overall and per answer
type:

- valid JSON: the output parses as the app's ``GeneratedQuery``;
- passes guard: valid, and either ``unsupported`` or its query passes ``guard_query``;
- right answer: an ``ok`` query with the target's answer type that returns the
  verified result, or ``unsupported`` for a question the logs can't answer.

    docker compose up -d opensearch
    python training/score_finetune.py --run query-lora-qwen25-coder-1p5b-v1 [--predictions PATH]

Without ``--predictions`` it downloads ``<run>/predictions.jsonl`` from the team's
Hugging Face repository (needs ``HF_TOKEN``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

TRAINING = Path(__file__).resolve().parent
sys.path.insert(0, str(TRAINING))

import pairs  # noqa: E402  (adds the repo and backend to sys.path)
from app.ask.guard import UnsafeQueryError, guard_query  # noqa: E402
from app.ask.query_agent import GeneratedQuery  # noqa: E402
from pydantic import ValidationError  # noqa: E402

DEFAULT_VALIDATION = TRAINING / "pairs" / "validation.jsonl"
DEFAULT_RESULTS = TRAINING / "results"
DEFAULT_HF_REPO = "logwhisperer-models/logwhisperer"
RATES = ("valid_json", "passes_guard", "correct")

Search = Callable[[dict[str, Any]], dict[str, Any]]


def parse_output(text: str) -> GeneratedQuery | None:
    """The model's answer as a GeneratedQuery, or None if it isn't one.

    Accepts the object on its own or with text around it (such as a code
    fence): the span from the first "{" to the last "}" is parsed.
    """
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        return GeneratedQuery.model_validate_json(text[start : end + 1])
    except (ValidationError, ValueError):
        return None


def score_prediction(
    pair: dict[str, Any], output: str, file_id: str, search: Search
) -> dict[str, Any]:
    """Check one prediction; any failure counts as wrong rather than stopping the run."""
    result: dict[str, Any] = {
        "id": pair["id"],
        "answer_type": pairs._kind(pair),
        "valid_json": False,
        "passes_guard": False,
        "correct": False,
        "reason": None,
    }
    predicted = parse_output(output)
    if predicted is None:
        result["reason"] = "not a GeneratedQuery JSON object"
        return result
    result["valid_json"] = True

    if predicted.status == "ok":
        try:
            guard_query(json.loads(predicted.query_json), file_id)
        except (UnsafeQueryError, ValueError, TypeError) as error:
            result["reason"] = f"guard: {error}"
            return result
    result["passes_guard"] = True

    target = pairs.target_of(pair)
    if predicted.status != target["status"]:
        result["reason"] = f"status {predicted.status}, expected {target['status']}"
        return result
    if predicted.status == "unsupported":
        result["correct"] = True
        return result
    if predicted.answer_type != pair["answer_type"]:
        result["reason"] = f"answer_type {predicted.answer_type}, expected {pair['answer_type']}"
        return result

    # Check the predicted query exactly as #150 checked the target.
    as_pair = {
        **pair,
        "messages": [*pair["messages"][:2], {"role": "assistant", "content": predicted.model_dump_json()}],
    }
    try:
        reason = pairs.verify(as_pair, file_id, search)
    except Exception as error:  # noqa: BLE001 - a bad query is a wrong answer, not a crash
        reason = f"search failed: {type(error).__name__}: {str(error)[:120]}"
    result["correct"] = reason is None
    result["reason"] = reason
    return result


def summarize(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Counts and rates overall and per answer type."""

    def rates(items: Sequence[dict[str, Any]]) -> dict[str, Any]:
        total = len(items)
        summary: dict[str, Any] = {"total": total}
        for name in RATES:
            count = sum(1 for item in items if item[name])
            summary[name] = count
            summary[f"{name}_rate"] = round(count / total, 4) if total else 0.0
        return summary

    by_type: dict[str, list[dict[str, Any]]] = {}
    for item in results:
        by_type.setdefault(item["answer_type"], []).append(item)
    return {
        **rates(results),
        "by_answer_type": {name: rates(items) for name, items in sorted(by_type.items())},
    }


def load_predictions(path: Path) -> dict[str, str]:
    """``id`` -> raw model output, from predictions.jsonl."""
    predictions = {}
    with path.open(encoding="utf-8") as file:
        for line in file:
            if line.strip():
                item = json.loads(line)
                predictions[item["id"]] = item["output"]
    return predictions


def load_pairs(path: Path) -> list[dict[str, Any]]:
    """The validation pairs written by training/pairs.py."""
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def download_predictions(run: str) -> Path:
    """Fetch ``<run>/predictions.jsonl`` from the team's Hugging Face repository."""
    from huggingface_hub import hf_hub_download

    token = os.environ.get("HF_TOKEN")
    if not token:
        raise FileNotFoundError("HF_TOKEN is not set; pass --predictions instead.")
    return Path(
        hf_hub_download(
            os.environ.get("HF_REPO") or DEFAULT_HF_REPO,
            f"{run}/predictions.jsonl",
            token=token,
        )
    )


def markdown_row(run: str, summary: dict[str, Any]) -> str:
    """A row for the fine-tuning table in docs/results.md."""

    def cell(stats: dict[str, Any], name: str) -> str:
        return f"{stats[name]}/{stats['total']} ({stats[f'{name}_rate']:.0%})"

    types = ", ".join(
        f"{name} {stats['correct']}/{stats['total']}"
        for name, stats in summary["by_answer_type"].items()
    )
    return (
        f"| {run} | {cell(summary, 'valid_json')} | {cell(summary, 'passes_guard')} "
        f"| {cell(summary, 'correct')} | {types} |"
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Any = None,
    expected_sha256: str = pairs.EXPECTED_SAMPLE_SHA256,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="run_name from the config")
    parser.add_argument("--predictions", type=Path, help="local predictions.jsonl")
    parser.add_argument("--pairs", type=Path, default=DEFAULT_VALIDATION)
    parser.add_argument("--sample", type=Path, default=pairs.DEFAULT_SAMPLE)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(pairs.REPO_ROOT / ".env")
    except ImportError:
        pass

    try:
        path = args.predictions or download_predictions(args.run)
        predictions = load_predictions(path)
    except Exception as error:  # noqa: BLE001 - missing, unreadable or not downloadable
        print(f"Can't read the predictions: {type(error).__name__}: {error}")
        return 1
    try:
        validation = load_pairs(args.pairs)
    except (OSError, ValueError) as error:
        print(f"Can't read the validation pairs: {error}")
        return 1

    if not args.sample.is_file() or pairs.sample_sha256(args.sample) != expected_sha256:
        print(f"{args.sample} is not the fixed demo sample (SHA-256 mismatch).")
        return 1
    lines = pairs.parse_sample(args.sample)
    file_id = uuid.uuid4().hex
    try:
        runner = runner or pairs.OpenSearchRunner()
        runner.index(file_id, lines)
    except Exception as error:  # noqa: BLE001 - any failure here means no OpenSearch
        print(f"OpenSearch can't be reached: {type(error).__name__}.")
        return 1
    try:
        results = [
            score_prediction(pair, predictions.get(pair["id"], ""), file_id, runner.search)
            for pair in validation
        ]
    finally:
        try:
            runner.cleanup(file_id)
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass

    summary = summarize(results)
    # Name where the predictions came from without a local (home folder) path.
    source = (
        args.predictions.name
        if args.predictions
        else f"{os.environ.get('HF_REPO') or DEFAULT_HF_REPO}/{args.run}/predictions.jsonl"
    )
    report = {"run": args.run, "predictions": source, **summary, "results": results}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{args.run}_validation.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name in RATES:
        print(f"{name}: {summary[name]}/{summary['total']} ({summary[f'{name}_rate']:.0%})")
    for name, stats in summary["by_answer_type"].items():
        print(f"  {name}: {stats['correct']}/{stats['total']} right")
    print(f"Wrote {out}")
    print(markdown_row(args.run, summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
