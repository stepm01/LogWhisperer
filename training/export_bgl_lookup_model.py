"""Train, evaluate and export the lookup-rule detector for BGL (#144 US-8-T-3, #184 US-8-T-6).

The rule is the backend's ``LookupRuleModel``: a unit is flagged when it has at
least one event and its event-count vector matches no normal training unit.
This script collects those vectors from the ``bgl_v1`` train part, reports
precision, recall and F1, and writes the model file the backend loads with
``LookupRuleModel.load(path, BglEventMatcher().event_ids)`` (#145).

- ``--rule v1`` (US-8-T-3): every event counts, no cap. Test F1 0.107: BGL's
  normal messages change over time, so units with a never-seen event get flagged.
- ``--rule v2`` (US-8-T-6, the default): only events seen in some training unit
  count, and each count is capped at ``--cap`` (chosen on validation with
  ``--tune``). The model file stores both settings.

    python training/bgl.py                                # once: cache units, write bgl_v1.json
    python training/export_bgl_lookup_model.py --tune     # validation table per cap, uses the best
    python training/export_bgl_lookup_model.py --test     # also the test scores (use once)

Needs BGL.log in data/raw/BGL/ (see scripts/README.md). The model file is not
committed (``models/`` is git-ignored); it is uploaded to the team's Hugging
Face repo under ``<model name>/`` when HF_TOKEN is set.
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
MODEL_NAMES = {"v1": "lookup-rule-bgl-v1", "v2": "lookup-rule-bgl-v2"}
MODEL_NAME = MODEL_NAMES["v1"]
CAPS: tuple[int | None, ...] = (1, 2, 3, 4, 5, 8, None)  # None: no cap
DEFAULT_CAP = 3  # chosen on validation with --tune (docs/results.md)
DEFAULT_HF_REPO = "logwhisperer-models/logwhisperer"
WANDB_PROJECT = "logwhisperer"
WANDB_ENTITY = "log-whisperer"


def count_vector(
    events: Iterable[str],
    event_ids: Sequence[str],
    counted: Iterable[str] | None = None,
    cap: int | None = None,
) -> tuple[int, ...]:
    """Counts per event ID in ``event_ids`` order, as the backend computes them.

    IDs outside ``event_ids`` (or outside ``counted``, when given) are ignored,
    and each count is capped at ``cap`` when given.
    """
    allowed = set(event_ids if counted is None else counted)
    column = {event_id: index for index, event_id in enumerate(event_ids) if event_id in allowed}
    counts = [0] * len(event_ids)
    for event_id in events:
        index = column.get(event_id)
        if index is not None:
            counts[index] += 1
    if cap is not None:
        counts = [min(count, cap) for count in counts]
    return tuple(counts)


def build_lookup_model(
    train_units: Iterable[bgl.Unit],
    event_ids: Sequence[str],
    rule: str = "v1",
    cap: int | None = DEFAULT_CAP,
) -> dict[str, Any]:
    """The model file contents: every distinct (v2: filtered, capped) vector of a normal training unit."""
    units = list(train_units)
    counted: list[str] | None = None
    if rule == "v2":
        seen = {event_id for unit in units for event_id in unit.events}
        counted = [event_id for event_id in event_ids if event_id in seen]
    elif rule != "v1":
        raise ValueError(f"unknown rule {rule!r}")
    cap = cap if rule == "v2" else None
    vectors: set[tuple[int, ...]] = set()
    normal_units = 0
    for unit in units:
        if not unit.anomalous:
            normal_units += 1
            vectors.add(count_vector(unit.events, event_ids, counted, cap))
    model: dict[str, Any] = {
        "type": MODEL_TYPE,
        "name": MODEL_NAMES[rule],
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
    if rule == "v2":
        model["counted_events"] = counted
        if cap is not None:
            model["count_cap"] = cap
    return model


def flags(model: dict[str, Any], units: Iterable[bgl.Unit]) -> list[bool]:
    """The backend's rule: some (counted) event, and a vector no normal training unit had."""
    normal = {tuple(vector) for vector in model["normal_vectors"]}
    counted, cap = model.get("counted_events"), model.get("count_cap")
    result = []
    for unit in units:
        vector = count_vector(unit.events, model["event_ids"], counted, cap)
        result.append(any(vector) and vector not in normal)
    return result


def tune(
    train_units: Sequence[bgl.Unit],
    validation_units: Sequence[bgl.Unit],
    event_ids: Sequence[str],
    caps: Sequence[int | None] = CAPS,
) -> tuple[int | None, list[dict[str, Any]]]:
    """Validation scores of v2 for each cap, and the cap with the best F1 (the smaller on a tie)."""
    table = []
    for cap in caps:
        model = build_lookup_model(train_units, event_ids, "v2", cap)
        table.append({"cap": cap, **evaluate(model, validation_units)})
    order = {cap: index for index, cap in enumerate(sorted(caps, key=lambda c: float("inf") if c is None else c))}
    best = max(table, key=lambda row: (row["f1"], -order[row["cap"]]))
    return best["cap"], table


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


def upload(files: dict[str, Path], api: Any = None, name: str = MODEL_NAME) -> str | None:
    """Upload ``{name in repo: local file}`` to ``<name>/``; None without HF_TOKEN."""
    if api is None:
        token = os.environ.get("HF_TOKEN")
        if not token:
            print("No HF_TOKEN: the model is kept locally, not uploaded.")
            return None
        from huggingface_hub import HfApi

        api = HfApi(token=token)
    repo = os.environ.get("HF_REPO") or DEFAULT_HF_REPO
    with tempfile.TemporaryDirectory() as folder:
        for file_name, path in files.items():
            Path(folder, file_name).write_bytes(path.read_bytes())
        api.upload_folder(
            repo_id=repo,
            folder_path=folder,
            path_in_repo=name,
            commit_message=f"Add {name}",
        )
    url = f"https://huggingface.co/{repo}/tree/main/{name}"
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
    parser.add_argument("--rule", choices=sorted(MODEL_NAMES), default="v2")
    parser.add_argument("--cap", type=int, default=DEFAULT_CAP, help="v2 count cap (default %(default)s)")
    parser.add_argument("--tune", action="store_true", help="v2: pick the cap on validation")
    args = parser.parse_args(argv)
    if args.cap < 1:
        parser.error("--cap must be 1 or more")

    try:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
    except ImportError:
        pass

    parts = bgl.load_bgl_v1_parts()
    cap: int | None = args.cap
    tuning: list[dict[str, Any]] | None = None
    if args.rule == "v2" and args.tune:
        cap, tuning = tune(parts["train"], parts["validation"], bgl.EVENT_IDS)
        print("cap   precision recall  F1   (validation)")
        for row in tuning:
            print(f"{row['cap'] or 'none':>4}  {row['precision']:.3f}     {row['recall']:.3f}   {row['f1']:.3f}")
        print(f"Chosen cap: {cap or 'none'}")
    model = build_lookup_model(parts["train"], bgl.EVENT_IDS, args.rule, cap)
    name = model["name"]
    metrics: dict[str, Any] = {
        "model": name,
        "rule": args.rule,
        "count_cap": model.get("count_cap"),
        "counted_events": len(model.get("counted_events") or model["event_ids"]),
        "split": "bgl_v1",
        "commit": git_commit(),
        "trained_on": model["trained_on"],
        "validation": evaluate(model, parts["validation"]),
    }
    if tuning is not None:
        metrics["tuning"] = tuning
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
            name=name,
            config={
                "split": "bgl_v1",
                "piece_lines": bgl.PIECE_LINES,
                "rule": args.rule,
                "count_cap": model.get("count_cap"),
                "commit": metrics["commit"],
            },
            dir=str(REPO_ROOT),
        )
        for part in ("validation", "test"):
            if part in metrics:
                run.summary.update({f"{part}/{key}": value for key, value in metrics[part].items()})
        url = upload({"bgl_lookup.json": args.out, "metrics.json": metrics_path}, name=name)
        if url:
            run.summary["hf_model"] = url
        run.finish()
    return 0


if __name__ == "__main__":
    sys.exit(main())
