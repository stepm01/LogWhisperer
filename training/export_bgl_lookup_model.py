"""Train, evaluate and export the lookup-rule detector for BGL (#144, US-8-T-3).

The rule is the backend's ``LookupRuleModel``: a unit is flagged when it has at
least one event and its event-count vector matches no normal training unit.
This script collects those vectors from the ``bgl_v1`` train part, reports
precision, recall and F1, and writes the model file the backend loads with
``LookupRuleModel.load(path, BglEventMatcher().event_ids)`` (#145).

    python training/bgl.py                          # once: cache units, write bgl_v1.json
    python training/export_bgl_lookup_model.py      # validation scores + models/bgl_lookup.json
    python training/export_bgl_lookup_model.py --test   # also the test scores (use once)

Needs BGL.log in data/raw/BGL/ (see scripts/README.md). The model file is not
committed (``models/`` is git-ignored); it is uploaded to the team's Hugging
Face repo under ``lookup-rule-bgl-v1/`` when HF_TOKEN is set.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

TRAINING = Path(__file__).resolve().parent
sys.path.insert(0, str(TRAINING))

import bgl  # noqa: E402  (adds backend/ to sys.path)

REPO_ROOT = bgl.REPO_ROOT
DEFAULT_OUT = REPO_ROOT / "models/bgl_lookup.json"
MODEL_TYPE = "lookup-rule"
MODEL_NAME = "lookup-rule-bgl-v1"
DEFAULT_HF_REPO = "logwhisperer-models/logwhisperer"
WANDB_PROJECT = "logwhisperer"
WANDB_ENTITY = "log-whisperer"


def count_vector(events: Iterable[str], event_ids: Sequence[str]) -> tuple[int, ...]:
    """Counts per event ID in ``event_ids`` order; unknown IDs are ignored, as in the backend."""
    column = {event_id: index for index, event_id in enumerate(event_ids)}
    counts = [0] * len(event_ids)
    for event_id in events:
        index = column.get(event_id)
        if index is not None:
            counts[index] += 1
    return tuple(counts)


def build_lookup_model(train_units: Iterable[bgl.Unit], event_ids: Sequence[str]) -> dict[str, Any]:
    """The model file contents: every distinct count vector of a normal training unit."""
    vectors: set[tuple[int, ...]] = set()
    normal_units = 0
    for unit in train_units:
        if not unit.anomalous:
            normal_units += 1
            vectors.add(count_vector(unit.events, event_ids))
    return {
        "type": MODEL_TYPE,
        "name": MODEL_NAME,
        "event_ids": list(event_ids),
        "normal_vectors": [list(vector) for vector in sorted(vectors)],
        "trained_on": {
            "split": "bgl_v1",
            "part": "train",
            "normal_units": normal_units,
            "distinct_vectors": len(vectors),
            "piece_lines": bgl.PIECE_LINES,
        },
    }


def flags(model: dict[str, Any], units: Iterable[bgl.Unit]) -> list[bool]:
    """The backend's rule: some event, and a vector no normal training unit had."""
    normal = {tuple(vector) for vector in model["normal_vectors"]}
    result = []
    for unit in units:
        vector = count_vector(unit.events, model["event_ids"])
        result.append(any(vector) and vector not in normal)
    return result


def scores(flagged: Sequence[bool], anomalous: Sequence[bool]) -> dict[str, float | int]:
    """Precision, recall and F1, plus the confusion counts behind them."""
    tp = sum(f and a for f, a in zip(flagged, anomalous, strict=True))
    fp = sum(f and not a for f, a in zip(flagged, anomalous, strict=True))
    fn = sum(a and not f for f, a in zip(flagged, anomalous, strict=True))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "units": len(anomalous),
        "anomalous": sum(anomalous),
    }


def evaluate(model: dict[str, Any], units: Sequence[bgl.Unit]) -> dict[str, float | int]:
    return scores(flags(model, units), [unit.anomalous for unit in units])


def upload(files: dict[str, Path], api: Any = None) -> str | None:
    """Upload ``{name in repo: local file}`` to ``lookup-rule-bgl-v1/``; None without HF_TOKEN."""
    if api is None:
        token = os.environ.get("HF_TOKEN")
        if not token:
            print("No HF_TOKEN: the model is kept locally, not uploaded.")
            return None
        from huggingface_hub import HfApi

        api = HfApi(token=token)
    repo = os.environ.get("HF_REPO") or DEFAULT_HF_REPO
    with tempfile.TemporaryDirectory() as folder:
        for name, path in files.items():
            Path(folder, name).write_bytes(path.read_bytes())
        api.upload_folder(
            repo_id=repo,
            folder_path=folder,
            path_in_repo=MODEL_NAME,
            commit_message=f"Add {MODEL_NAME}",
        )
    url = f"https://huggingface.co/{repo}/tree/main/{MODEL_NAME}"
    print(f"Uploaded to {url}")
    return url


def git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--test", action="store_true", help="also score the test part (once)")
    parser.add_argument("--no-upload", action="store_true", help="skip W&B and Hugging Face")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
    except ImportError:
        pass

    parts = bgl.load_bgl_v1_parts()
    model = build_lookup_model(parts["train"], bgl.EVENT_IDS)
    metrics: dict[str, Any] = {
        "model": MODEL_NAME,
        "split": "bgl_v1",
        "commit": git_commit(),
        "trained_on": model["trained_on"],
        "validation": evaluate(model, parts["validation"]),
    }
    if args.test:
        metrics["test"] = evaluate(model, parts["test"])

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(model) + "\n", encoding="utf-8")
    metrics_path = args.out.with_name("bgl_lookup_metrics.json")
    metrics_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    print(f"Wrote {args.out} ({model['trained_on']['distinct_vectors']} normal vectors)")

    if not args.no_upload:
        import wandb

        if not os.environ.get("WANDB_API_KEY") and not os.environ.get("WANDB_MODE"):
            os.environ["WANDB_MODE"] = "offline"
        run = wandb.init(
            entity=os.environ.get("WANDB_ENTITY") or WANDB_ENTITY,
            project=WANDB_PROJECT,
            name=MODEL_NAME,
            config={"split": "bgl_v1", "piece_lines": bgl.PIECE_LINES, "commit": metrics["commit"]},
            dir=str(REPO_ROOT),
        )
        for part in ("validation", "test"):
            if part in metrics:
                run.summary.update({f"{part}/{key}": value for key, value in metrics[part].items()})
        url = upload({"bgl_lookup.json": args.out, "metrics.json": metrics_path})
        if url:
            run.summary["hf_model"] = url
        run.finish()
    return 0


if __name__ == "__main__":
    sys.exit(main())
