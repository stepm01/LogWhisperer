"""Chronological train/validation/test split of Loghub HDFS_v1 blocks (hdfs_v2).

``hdfs_v1`` assigns blocks to parts with a seeded hash, so test blocks mostly
repeat patterns seen in training and even a lookup rule scores F1 0.990 (Spike
#17). ``hdfs_v2`` instead orders blocks by when their first log line was written:
the earliest 60% train, the next 20% validate and the latest 20% test.

Unlike v1, this split can't be recomputed from the block ID alone, so use
``load_hdfs_v2_parts()`` to rebuild it from the dataset. It checks the result
against the committed ``hdfs_v2.json`` and refuses to return a different split.

Build or verify the split file (reads data/raw/HDFS_v1/, about 4 minutes once)::

    python training/splits/hdfs_v2.py
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data/raw/HDFS_v1"
DEFAULT_CACHE = REPO_ROOT / "data/processed/hdfs_v1_block_first_lines.json.gz"
DEFAULT_SPLIT_FILE = Path(__file__).resolve().parent / "hdfs_v2.json"

SPLIT_NAME = "hdfs_v2"
PARTS = ("train", "validation", "test")

# block_id -> (ISO timestamp of its first line, 1-based line number of that line)
FirstLines = dict[str, tuple[str, int]]


def first_lines(log_lines: Iterable[str]) -> FirstLines:
    """Find the first line that mentions each block, using the app's own parser."""
    if str(REPO_ROOT / "backend") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "backend"))
    from app.parsing import parse_line

    found: FirstLines = {}
    for line_no, line in enumerate(log_lines, start=1):
        parsed = parse_line(line, line_no)
        if not parsed.parsed or parsed.timestamp is None:
            continue
        for block_id in parsed.block_ids:
            if block_id not in found:
                found[block_id] = (parsed.timestamp.isoformat(), line_no)
    return found


def load_first_lines(data_dir: Path, cache: Path) -> FirstLines:
    """Read ``HDFS.log`` once and reuse the result from the cache afterwards."""
    if cache.is_file():
        with gzip.open(cache, "rt", encoding="utf-8") as stored:
            return {block: (stamp, line_no) for block, (stamp, line_no) in json.load(stored).items()}

    with (data_dir / "HDFS.log").open(encoding="utf-8", errors="replace") as log_file:
        found = first_lines(log_file)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(cache, "wt", encoding="utf-8") as stored:
        json.dump(found, stored)
    return found


def load_labels(path: Path) -> dict[str, int]:
    """Read Loghub's labels as block ID -> 1 (anomaly) or 0 (normal)."""
    with path.open(newline="", encoding="utf-8") as labels_file:
        return {
            row["BlockId"]: 1 if row["Label"] == "Anomaly" else 0
            for row in csv.DictReader(labels_file)
        }


def order_blocks(block_ids: Iterable[str], first: FirstLines) -> list[str]:
    """Order blocks by first-line time, then first line number, then block ID.

    Many blocks start in the same second, so the last two keys make the order
    (and so the split) deterministic.
    """
    ids = list(block_ids)
    missing = [block_id for block_id in ids if block_id not in first]
    if missing:
        raise ValueError(f"{len(missing)} labelled blocks have no log line, e.g. {missing[:3]}")
    return sorted(ids, key=lambda block_id: (*first[block_id], block_id))


def cut(ordered: list[str]) -> dict[str, list[str]]:
    """Cut an ordered list: first 60% train, next 20% validation, last 20% test."""
    train_end = len(ordered) * 60 // 100
    validation_end = len(ordered) * 80 // 100
    return {
        "train": ordered[:train_end],
        "validation": ordered[train_end:validation_end],
        "test": ordered[validation_end:],
    }


def ids_checksum(block_ids: Iterable[str]) -> str:
    """SHA-256 of the sorted IDs, one per line (same convention as hdfs_v1)."""
    return hashlib.sha256("\n".join(sorted(block_ids)).encode()).hexdigest()


def build_split(labels: dict[str, int], first: FirstLines) -> tuple[dict, dict[str, list[str]]]:
    """Split the labelled blocks; return the split file contents and the IDs per part."""
    parts = cut(order_blocks(labels, first))
    summary = {
        "name": SPLIT_NAME,
        "dataset": "Loghub HDFS_v1 (anomaly_label.csv, one example per block ID)",
        "unit": "block_id",
        "seed": None,
        "method": (
            "Sort all labelled blocks by (timestamp of the block's first log line, "
            "line number of that line, block_id). With n blocks: "
            "train = first n*60//100, validation = up to n*80//100, test = the rest. "
            "Timestamps come from the app's parse_line and are treated as UTC."
        ),
        "code": "training/splits/hdfs_v2.py: load_hdfs_v2_parts()",
        "parts": {
            part: {
                "blocks": len(ids),
                "anomalies": sum(labels[block_id] for block_id in ids),
                "first_line_from": first[ids[0]][0],
                "first_line_to": first[ids[-1]][0],
                "sha256_of_sorted_ids": ids_checksum(ids),
            }
            for part, ids in parts.items()
        },
    }
    return summary, parts


def check_against_saved(summary: dict, split_file: Path) -> None:
    """Fail if the rebuilt split differs from the committed one (never edit a used split)."""
    saved = json.loads(split_file.read_text())
    if saved["parts"] != summary["parts"]:
        raise ValueError(
            f"{split_file} doesn't match the rebuilt split. Check the dataset is "
            "Loghub HDFS_v1; never edit a split anyone has trained on."
        )


def load_hdfs_v2_parts(
    data_dir: Path = DEFAULT_DATA_DIR,
    cache: Path = DEFAULT_CACHE,
    split_file: Path = DEFAULT_SPLIT_FILE,
) -> dict[str, list[str]]:
    """Rebuild the block IDs of each part (in chronological order), verified against
    the committed ``hdfs_v2.json`` checksums."""
    labels = load_labels(data_dir / "preprocessed/anomaly_label.csv")
    summary, parts = build_split(labels, load_first_lines(data_dir, cache))
    check_against_saved(summary, split_file)
    return parts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--split-file", type=Path, default=DEFAULT_SPLIT_FILE)
    args = parser.parse_args()

    labels = load_labels(args.data_dir / "preprocessed/anomaly_label.csv")
    summary, _ = build_split(labels, load_first_lines(args.data_dir, args.cache))

    if args.split_file.is_file():
        check_against_saved(summary, args.split_file)
        print(f"{args.split_file} matches the rebuilt split.")
    else:
        args.split_file.write_text(json.dumps(summary, indent=2) + "\n")
        print(f"wrote {args.split_file}")
    for part in PARTS:
        info = summary["parts"][part]
        rate = info["anomalies"] / info["blocks"]
        print(
            f"{part:<11}{info['blocks']:>8,} blocks  {info['anomalies']:>6,} anomalies "
            f"({rate:.1%})  {info['first_line_from']} to {info['first_line_to']}"
        )


if __name__ == "__main__":
    main()
