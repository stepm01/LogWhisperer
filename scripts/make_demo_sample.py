"""Build a demo sample of HDFS_v1 that shows WARN lines and anomalous blocks (#57).

The first 100k lines of HDFS.log are all INFO and hold few anomalies, so filters
and anomaly flags look empty in a demo. This script takes whole blocks from the
test split only (training/splits/hdfs_v1.json), so the demo never shows a model
the data it trained on:

- a fixed number of labelled anomalous blocks, then
- randomly chosen normal blocks until the sample reaches the target size.

About a quarter of normal blocks contain WARN lines, so the random fill brings
plenty of them. Lines keep their original order, so each block's sequence stays
intact. Same inputs and seed give the same output.

Usage (from the repo root, standard library only):
    python3 scripts/make_demo_sample.py
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BLOCK_ID_PATTERN = re.compile(r"blk_-?\d+")  # same as backend/app/parsing/hdfs.py
SPLIT_PERCENTAGES = {"train": 60, "validation": 20, "test": 20}


@dataclass
class BlockStats:
    lines: int = 0
    warn_lines: int = 0


def split_part(block_id: str, seed: int) -> str:
    """Assign a block to train, validation or test (the rule in hdfs_v1.json)."""
    digest = hashlib.sha256(f"{seed}:{block_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") % 100
    upper = 0
    for part, percentage in SPLIT_PERCENTAGES.items():
        upper += percentage
        if bucket < upper:
            return part
    raise AssertionError("SPLIT_PERCENTAGES must add up to 100")


def ids_checksum(block_ids: Iterable[str]) -> str:
    """SHA-256 of the sorted IDs, one per line, as stored in the split file."""
    return hashlib.sha256("\n".join(sorted(block_ids)).encode()).hexdigest()


def load_labels(path: Path) -> dict[str, str]:
    """Read Loghub's anomaly_label.csv as {block_id: "Anomaly" | "Normal"}."""
    with path.open(newline="") as file:
        return {row["BlockId"]: row["Label"] for row in csv.DictReader(file)}


def load_test_blocks(labels: dict[str, str], split: dict) -> set[str]:
    """Rebuild the split's test part and check it against the split file."""
    ids = {
        block_id for block_id in labels if split_part(block_id, split["seed"]) == "test"
    }
    expected = split["parts"]["test"]
    if (
        len(ids) != expected["blocks"]
        or ids_checksum(ids) != expected["sha256_of_sorted_ids"]
    ):
        raise ValueError(
            f"Test blocks don't match {split['name']}: got {len(ids):,}, "
            f"expected {expected['blocks']:,}. Is this the right anomaly_label.csv?"
        )
    return ids


def block_id_of(line: str) -> str | None:
    """Return the block a line belongs to (HDFS lines name exactly one)."""
    match = BLOCK_ID_PATTERN.search(line)
    return match.group() if match else None


def is_warn(line: str) -> bool:
    """True if the level field (fourth on the line) is WARN."""
    fields = line.split(None, 4)
    return len(fields) > 3 and fields[3] == "WARN"


def count_lines(log_path: Path, wanted: set[str]) -> dict[str, BlockStats]:
    """First pass: count lines and WARN lines for each wanted block."""
    stats: dict[str, BlockStats] = {}
    with log_path.open(encoding="utf-8", errors="replace") as file:
        for line in file:
            block_id = block_id_of(line)
            if block_id not in wanted:
                continue
            block = stats.setdefault(block_id, BlockStats())
            block.lines += 1
            block.warn_lines += is_warn(line)
    return stats


def choose_blocks(
    labels: dict[str, str],
    stats: dict[str, BlockStats],
    anomalies: int,
    target_lines: int,
    seed: int,
) -> list[str]:
    """Pick the anomalous blocks, then fill with normal blocks up to target_lines."""
    rng = random.Random(seed)
    anomalous = sorted(b for b in stats if labels[b] == "Anomaly")
    normal = sorted(b for b in stats if labels[b] == "Normal")
    if len(anomalous) < anomalies:
        raise ValueError(
            f"Only {len(anomalous)} anomalous test blocks, asked for {anomalies}."
        )
    rng.shuffle(anomalous)
    rng.shuffle(normal)

    chosen = anomalous[:anomalies]
    total = sum(stats[b].lines for b in chosen)
    for block_id in normal:
        if total >= target_lines:
            break
        chosen.append(block_id)
        total += stats[block_id].lines
    return chosen


def write_sample(log_path: Path, chosen: set[str], out_path: Path) -> Counter[str]:
    """Second pass: copy the chosen blocks' lines in their original order."""
    levels: Counter[str] = Counter()
    with (
        log_path.open(encoding="utf-8", errors="replace") as source,
        out_path.open("w", encoding="utf-8") as out,
    ):
        for line in source:
            if block_id_of(line) in chosen:
                out.write(line)
                levels["WARN" if is_warn(line) else "other"] += 1
    return levels


def write_labels(
    path: Path, chosen: list[str], labels: dict[str, str], stats: dict[str, BlockStats]
) -> None:
    """Write BlockId,Label (as in Loghub) plus each block's line and WARN counts."""
    with path.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["BlockId", "Label", "Lines", "WarnLines"])
        for block_id in sorted(chosen):
            block = stats[block_id]
            writer.writerow([block_id, labels[block_id], block.lines, block.warn_lines])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data/raw/HDFS_v1")
    parser.add_argument(
        "--split", type=Path, default=REPO_ROOT / "training/splits/hdfs_v1.json"
    )
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data/samples")
    parser.add_argument("--target-lines", type=int, default=100_000)
    parser.add_argument("--anomalies", type=int, default=150)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)

    log_path = args.data_dir / "HDFS.log"
    labels_path = args.data_dir / "preprocessed/anomaly_label.csv"
    for path in (log_path, labels_path):
        if not path.exists():
            sys.exit(
                f"Missing {path}. Download and unzip HDFS_v1 into {args.data_dir} first."
            )

    labels = load_labels(labels_path)
    split = json.loads(args.split.read_text())
    stats = count_lines(log_path, load_test_blocks(labels, split))
    chosen = choose_blocks(labels, stats, args.anomalies, args.target_lines, args.seed)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    sample_path = args.out_dir / "hdfs_demo.log"
    levels = write_sample(log_path, set(chosen), sample_path)
    write_labels(args.out_dir / "hdfs_demo_labels.csv", chosen, labels, stats)

    print(
        f"Wrote {sample_path}: {levels.total():,} lines ({levels['WARN']:,} WARN) "
        f"from {len(chosen):,} test blocks ({args.anomalies} anomalous)."
    )


if __name__ == "__main__":
    main()
