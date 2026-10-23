"""Baseline anomaly detector for Loghub HDFS_v1: Isolation Forest on event counts.

Pipeline: parse HDFS.log with the app's own parser, map each message to a
Loghub event template, count events per block ID, split blocks into
train/validation/test with a seeded hash, train an Isolation Forest, and report
precision, recall and F1. Settings are chosen on validation; test is scored once
per variant and never used for tuning.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import precision_recall_fscore_support

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data/raw/HDFS_v1"
DEFAULT_CACHE = REPO_ROOT / "data/processed/hdfs_v1_event_counts.npz"
DEFAULT_SPLIT_FILE = REPO_ROOT / "training/splits/hdfs_v1.json"
DEFAULT_RESULTS = Path(__file__).resolve().parent / "results.json"

SEED = 42
SPLIT_NAME = "hdfs_v1"
SPLIT_PERCENTAGES = {"train": 60, "validation": 20, "test": 20}
WILDCARD = "[*]"


@dataclass(frozen=True)
class EventCounts:
    """Event-count vectors: one row per block, one column per event ID."""

    block_ids: list[str]
    event_ids: list[str]
    counts: np.ndarray
    lines_total: int
    lines_unparsed: int
    lines_unmatched: int


@dataclass(frozen=True)
class Scores:
    """Precision, recall and F1 for the anomaly class."""

    precision: float
    recall: float
    f1: float


# --- Events -----------------------------------------------------------------


def template_to_pattern(template: str) -> str:
    """Turn a Loghub template such as ``[*]Served block[*]to[*]`` into a regex."""
    parts = [re.escape(part) for part in template.split(WILDCARD)]
    return ".*?".join(parts)


def load_templates(path: Path) -> list[tuple[str, str]]:
    """Read ``(event_id, template)`` pairs from Loghub's HDFS template CSV."""
    frame = pd.read_csv(path)
    return list(zip(frame["EventId"], frame["EventTemplate"], strict=True))


class EventMatcher:
    """Maps a log message to the ID of the first template it fully matches.

    Templates with more literal text are tried first, so a generic template
    can't claim a line that a more specific one describes.
    """

    def __init__(self, templates: Iterable[tuple[str, str]]) -> None:
        ordered = sorted(
            templates,
            key=lambda item: -len(item[1].replace(WILDCARD, "")),
        )
        self.event_ids = sorted(event_id for event_id, _ in ordered)
        self._group_to_event = {}
        alternatives = []
        for index, (event_id, template) in enumerate(ordered):
            group = f"t{index}"
            self._group_to_event[group] = event_id
            alternatives.append(f"(?P<{group}>{template_to_pattern(template)})")
        self._pattern = re.compile("|".join(alternatives))

    def match(self, message: str) -> str | None:
        """Return the event ID for ``message``, or None if no template fits."""
        found = self._pattern.fullmatch(message.strip())
        return self._group_to_event[found.lastgroup] if found else None


def count_events(log_lines: Iterable[str], matcher: EventMatcher) -> EventCounts:
    """Count each event per block ID. A line naming several blocks counts for each."""
    # Use the app's own HDFS parser (backend/app/parsing), so this spike tests it too.
    if str(REPO_ROOT / "backend") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "backend"))
    from app.parsing import parse_line

    column ={event_id: index for index, event_id in enumerate(matcher.event_ids)}
    rows: dict[str, np.ndarray] = {}
    lines_total = lines_unparsed = lines_unmatched = 0

    for line_no, line in enumerate(log_lines, start=1):
        lines_total += 1
        parsed = parse_line(line, line_no)
        if not parsed.parsed:
            lines_unparsed += 1
            continue
        event_id = matcher.match(parsed.message or "")
        if event_id is None:
            lines_unmatched += 1
            continue
        for block_id in set(parsed.block_ids):
            row = rows.get(block_id)
            if row is None:
                row = rows[block_id] = np.zeros(len(column), dtype=np.int32)
            row[column[event_id]] += 1

    block_ids = sorted(rows)
    counts = (
        np.stack([rows[block_id] for block_id in block_ids])
        if block_ids
        else np.zeros((0, len(column)), dtype=np.int32)
    )
    return EventCounts(
        block_ids=block_ids,
        event_ids=matcher.event_ids,
        counts=counts,
        lines_total=lines_total,
        lines_unparsed=lines_unparsed,
        lines_unmatched=lines_unmatched,
    )


def load_or_count_events(data_dir: Path, cache: Path) -> EventCounts:
    """Count events from ``HDFS.log``, reusing the cached result when present."""
    if cache.is_file():
        stored = np.load(cache, allow_pickle=False)
        return EventCounts(
            block_ids=stored["block_ids"].tolist(),
            event_ids=stored["event_ids"].tolist(),
            counts=stored["counts"],
            lines_total=int(stored["stats"][0]),
            lines_unparsed=int(stored["stats"][1]),
            lines_unmatched=int(stored["stats"][2]),
        )

    matcher = EventMatcher(load_templates(data_dir / "preprocessed/HDFS.log_templates.csv"))
    with (data_dir / "HDFS.log").open(encoding="utf-8", errors="replace") as log_file:
        events = count_events(log_file, matcher)

    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        cache,
        block_ids=np.array(events.block_ids),
        event_ids=np.array(events.event_ids),
        counts=events.counts,
        stats=np.array([events.lines_total, events.lines_unparsed, events.lines_unmatched]),
    )
    return events


def compare_with_loghub(events: EventCounts, matrix_path: Path) -> dict[str, int]:
    """Compare our counts with Loghub's own event occurrence matrix, block by block."""
    theirs = pd.read_csv(matrix_path).set_index("BlockId")
    columns = [event_id for event_id in events.event_ids if event_id in theirs.columns]
    ours = pd.DataFrame(events.counts, index=events.block_ids, columns=events.event_ids)
    shared = ours.index.intersection(theirs.index)
    differs = (
        ours.loc[shared, columns].to_numpy() != theirs.loc[shared, columns].to_numpy()
    ).any(axis=1)
    return {
        "blocks_ours": len(ours),
        "blocks_loghub": len(theirs),
        "blocks_shared": len(shared),
        "blocks_with_different_counts": int(differs.sum()),
        "events_compared": len(columns),
    }


# --- Split ------------------------------------------------------------------


def split_part(block_id: str, seed: int = SEED) -> str:
    """Assign a block to train, validation or test from a seeded hash of its ID."""
    digest = hashlib.sha256(f"{seed}:{block_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") % 100
    upper = 0
    for part, percentage in SPLIT_PERCENTAGES.items():
        upper += percentage
        if bucket < upper:
            return part
    raise AssertionError("SPLIT_PERCENTAGES must add up to 100")


def ids_checksum(block_ids: Iterable[str]) -> str:
    """SHA-256 of the sorted IDs, one per line, so anyone can check their split."""
    return hashlib.sha256("\n".join(sorted(block_ids)).encode()).hexdigest()


def build_split(labels: pd.Series, seed: int = SEED) -> tuple[dict, dict[str, list[str]]]:
    """Split labelled blocks; return the split file contents and the IDs per part."""
    parts: dict[str, list[str]] = {part: [] for part in SPLIT_PERCENTAGES}
    for block_id in labels.index:
        parts[split_part(block_id, seed)].append(block_id)

    summary = {
        "name": SPLIT_NAME,
        "dataset": "Loghub HDFS_v1 (anomaly_label.csv, one example per block ID)",
        "unit": "block_id",
        "seed": seed,
        "method": (
            "bucket = int.from_bytes(sha256(f'{seed}:{block_id}').digest()[:8], 'big') % 100; "
            "train if bucket < 60, validation if bucket < 80, else test"
        ),
        "code": "spikes/17-baseline-model/baseline.py: split_part()",
        "parts": {
            part: {
                "blocks": len(ids),
                "anomalies": int((labels.loc[ids] == 1).sum()),
                "sha256_of_sorted_ids": ids_checksum(ids),
            }
            for part, ids in parts.items()
        },
    }
    return summary, parts


def load_labels(path: Path) -> pd.Series:
    """Read Loghub's labels as a Series of 1 (anomaly) or 0 (normal) by block ID."""
    frame = pd.read_csv(path)
    return frame.set_index("BlockId")["Label"].map({"Anomaly": 1, "Normal": 0}).astype(int)


# --- Model ------------------------------------------------------------------


def tfidf(train: np.ndarray, *others: np.ndarray) -> list[np.ndarray]:
    """TF-IDF weighting fitted on train, then zero-mean per column (as in loglizer)."""
    document_frequency = (train > 0).sum(axis=0)
    idf = np.log(len(train) / (document_frequency + 1e-8))
    weighted = [matrix * idf for matrix in (train, *others)]
    mean = weighted[0].mean(axis=0)
    return [matrix - mean for matrix in weighted]


def scores_at(labels: np.ndarray, flagged: np.ndarray) -> Scores:
    """Precision, recall and F1 for the anomaly class."""
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, flagged, average="binary", zero_division=0
    )
    return Scores(float(precision), float(recall), float(f1))


def best_threshold(labels: np.ndarray, anomaly_scores: np.ndarray) -> float:
    """The score cut-off with the highest F1 on these (validation) labels."""
    candidates = np.unique(np.quantile(anomaly_scores, np.linspace(0.5, 0.999, 500)))
    f1s = [scores_at(labels, anomaly_scores >= cut).f1 for cut in candidates]
    return float(candidates[int(np.argmax(f1s))])


def run_variant(
    name: str,
    features: dict[str, np.ndarray],
    labels: dict[str, np.ndarray],
    normal_only: bool,
    seed: int,
) -> dict:
    """Train one Isolation Forest and score it with two threshold rules."""
    train_x = features["train"][labels["train"] == 0] if normal_only else features["train"]
    model = IsolationForest(n_estimators=200, random_state=seed, n_jobs=-1)
    started = perf_counter()
    model.fit(train_x)
    fit_seconds = perf_counter() - started

    # score_samples is higher for normal points; flip it so higher means more anomalous.
    anomaly = {part: -model.score_samples(features[part]) for part in ("validation", "test")}
    default_cut = -model.offset_
    tuned_cut = best_threshold(labels["validation"], anomaly["validation"])

    result = {"variant": name, "trained_on_blocks": len(train_x), "fit_seconds": round(fit_seconds, 2)}
    for rule, cut in (("default", default_cut), ("tuned_on_validation", tuned_cut)):
        result[rule] = {
            part: scores_at(labels[part], anomaly[part] >= cut).__dict__
            for part in ("validation", "test")
        }
    return result


def unseen_vector_check(counts: dict[str, np.ndarray], labels: dict[str, np.ndarray]) -> dict:
    """Sanity check, not a model: flag any block whose exact count vector no normal
    training block had. Shows how far a lookup table gets on HDFS."""
    seen = {row.tobytes() for row in counts["train"][labels["train"] == 0]}
    return {
        "variant": "unseen count vector (sanity check)",
        "distinct_normal_vectors_in_train": len(seen),
        **{
            part: scores_at(
                labels[part], np.array([row.tobytes() not in seen for row in counts[part]])
            ).__dict__
            for part in ("validation", "test")
        },
    }


# --- Command line -------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--split-file", type=Path, default=DEFAULT_SPLIT_FILE)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args()

    started = perf_counter()
    events = load_or_count_events(args.data_dir, args.cache)
    print(
        f"lines: {events.lines_total:,}  unparsed: {events.lines_unparsed:,}  "
        f"no template: {events.lines_unmatched:,}  blocks: {len(events.block_ids):,}  "
        f"events: {len(events.event_ids)}  ({perf_counter() - started:.0f}s)"
    )

    check = compare_with_loghub(
        events, args.data_dir / "preprocessed/Event_occurrence_matrix.csv"
    )
    print("check against Loghub's event matrix:", check)

    labels = load_labels(args.data_dir / "preprocessed/anomaly_label.csv")
    split, parts = build_split(labels)
    if args.split_file.is_file():
        saved = json.loads(args.split_file.read_text())
        if saved["parts"] != split["parts"]:
            raise SystemExit(f"{args.split_file} doesn't match this split; never edit a used split.")
    else:
        args.split_file.parent.mkdir(parents=True, exist_ok=True)
        args.split_file.write_text(json.dumps(split, indent=2) + "\n")
    print("split:", {part: info["blocks"] for part, info in split["parts"].items()})

    matrix = pd.DataFrame(events.counts, index=events.block_ids, columns=events.event_ids)
    counts = {part: matrix.reindex(ids, fill_value=0).to_numpy(np.float64) for part, ids in parts.items()}
    part_labels = {part: labels.loc[ids].to_numpy() for part, ids in parts.items()}
    weighted = dict(zip(parts, tfidf(counts["train"], counts["validation"], counts["test"])))

    variants = [
        ("counts", counts, False),
        ("counts, normal blocks only", counts, True),
        ("tf-idf", weighted, False),
        ("tf-idf, normal blocks only", weighted, True),
    ]
    results = [run_variant(name, feats, part_labels, normal_only, SEED) for name, feats, normal_only in variants]

    best = max(results, key=lambda r: r["tuned_on_validation"]["validation"]["f1"])
    print(f"\n{'variant':<28}{'rule':<22}{'val F1':>8}{'test P':>8}{'test R':>8}{'test F1':>9}")
    for result in results:
        for rule in ("default", "tuned_on_validation"):
            val, test = result[rule]["validation"], result[rule]["test"]
            print(
                f"{result['variant']:<28}{rule:<22}{val['f1']:>8.3f}"
                f"{test['precision']:>8.3f}{test['recall']:>8.3f}{test['f1']:>9.3f}"
            )
    print(f"\nchosen on validation F1: {best['variant']} (tuned threshold)")

    lookup = unseen_vector_check(counts, part_labels)
    test = lookup["test"]
    print(
        f"sanity check, unseen count vector: val F1 {lookup['validation']['f1']:.3f}  "
        f"test P {test['precision']:.3f}  R {test['recall']:.3f}  F1 {test['f1']:.3f}  "
        f"({lookup['distinct_normal_vectors_in_train']} distinct normal vectors in train)"
    )

    args.results.write_text(
        json.dumps(
            {
                "lines": {
                    "total": events.lines_total,
                    "unparsed": events.lines_unparsed,
                    "no_template": events.lines_unmatched,
                },
                "check_against_loghub": check,
                "split": split["parts"],
                "variants": results,
                "chosen": best["variant"],
                "sanity_check": lookup,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
