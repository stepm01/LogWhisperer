"""Build a demo sample of Loghub's BGL log for Story 8 (#139).

BGL's first column is Loghub's label: ``-`` for a normal line, otherwise an alert
category. A real system doesn't write it and it gives the answer away, so this
script writes two files from one contiguous slice of the log:

- ``bgl_demo.log``: the lines without the label column, which is what users upload;
- ``bgl_demo_labels.csv``: ``line_no,label`` for training and evaluation only.
  ``line_no`` is the 1-based line in ``bgl_demo.log``, so it matches the ``line_no``
  the app assigns on upload.

The slice is the window of ``--lines`` lines (default 100,000) with the most
distinct alert categories, tried every ``--step`` lines (default 10,000); the
earliest window wins a tie. Pass ``--start`` to take a specific slice instead.
Same input and options give byte-identical output.

Usage (from the repo root, standard library only):
    python3 scripts/make_bgl_sample.py
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NORMAL = "-"
LOG_NAME = "bgl_demo.log"
LABELS_NAME = "bgl_demo_labels.csv"


@dataclass(frozen=True)
class Sample:
    """What was written: where the slice starts and how the output hashes."""

    start: int  # 0-based line offset in BGL.log
    lines: int
    alerts: int
    categories: dict[str, int]  # alert category -> lines in the slice
    log_sha256: str
    labels_sha256: str


def split_label(raw: bytes, line_no: int) -> tuple[str, bytes]:
    """Split one source line into its label and the rest (which starts at the epoch)."""
    label, space, rest = raw.partition(b" ")
    if not space:
        raise ValueError(f"line {line_no} has no label column: {raw[:60]!r}")
    return label.decode("ascii", errors="replace"), rest


def window_stats(log_path: Path, step: int) -> tuple[list[tuple[int, set[str]]], int]:
    """Alert lines and alert categories in each block of ``step`` lines, plus the line count."""
    blocks: list[tuple[int, set[str]]] = []
    alerts, categories, count = 0, set(), 0
    with log_path.open("rb") as file:
        for number, raw in enumerate(file, 1):
            label, _ = split_label(raw, number)
            if label != NORMAL:
                alerts += 1
                categories.add(label)
            count = number
            if number % step == 0:
                blocks.append((alerts, categories))
                alerts, categories = 0, set()
    if count % step:
        blocks.append((alerts, categories))
    return blocks, count


def choose_start(log_path: Path, lines: int, step: int) -> int:
    """Start (0-based line offset) of the window with the most distinct alert categories."""
    blocks, count = window_stats(log_path, step)
    if count < lines:
        raise ValueError(f"{log_path.name} has only {count} lines, asked for {lines}.")
    span = -(-lines // step)  # blocks per window, rounded up
    best_start, best_categories = 0, -1
    for first in range(0, max(len(blocks) - span, 0) + 1):
        start = first * step
        if start + lines > count:
            break
        window = set().union(*(categories for _, categories in blocks[first : first + span]))
        if len(window) > best_categories:  # strict: the earliest window wins a tie
            best_start, best_categories = start, len(window)
    return best_start


def write_sample(
    log_path: Path, start: int, lines: int, out_log: Path, out_labels: Path
) -> Sample:
    """Copy ``lines`` lines from offset ``start``, splitting the label off each line."""
    categories: Counter[str] = Counter()
    written = 0
    log_hash, labels_hash = hashlib.sha256(), hashlib.sha256()
    out_log.parent.mkdir(parents=True, exist_ok=True)
    with (
        log_path.open("rb") as source,
        out_log.open("wb") as log_out,
        out_labels.open("wb") as labels_out,
    ):
        header = b"line_no,label\n"
        labels_out.write(header)
        labels_hash.update(header)
        for number, raw in enumerate(source, 1):
            if number <= start:
                continue
            if written == lines:
                break
            label, rest = split_label(raw, number)
            if not rest.endswith(b"\n"):
                rest += b"\n"
            written += 1
            row = f"{written},{label}\n".encode("ascii")
            log_out.write(rest)
            log_hash.update(rest)
            labels_out.write(row)
            labels_hash.update(row)
            if label != NORMAL:
                categories[label] += 1
    if written < lines:
        raise ValueError(
            f"{log_path.name} has only {start + written} lines; "
            f"can't take {lines} from line {start}."
        )
    return Sample(
        start=start,
        lines=written,
        alerts=sum(categories.values()),
        categories=dict(categories),
        log_sha256=log_hash.hexdigest(),
        labels_sha256=labels_hash.hexdigest(),
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data/raw/BGL")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data/samples")
    parser.add_argument("--lines", type=int, default=100_000, help="slice length")
    parser.add_argument("--step", type=int, default=10_000, help="window search step")
    parser.add_argument("--start", type=int, help="0-based line offset (default: best window)")
    args = parser.parse_args(argv)

    log_path = args.data_dir / "BGL.log"
    if not log_path.exists():
        raise SystemExit(f"{log_path} not found. See scripts/README.md for the download steps.")

    start = args.start if args.start is not None else choose_start(log_path, args.lines, args.step)
    sample = write_sample(
        log_path, start, args.lines, args.out_dir / LOG_NAME, args.out_dir / LABELS_NAME
    )

    flagged = ", ".join(f"{name} {count:,}" for name, count in sorted(sample.categories.items()))
    print(f"Slice: lines {start + 1:,} to {start + sample.lines:,} of {log_path.name}")
    print(f"{sample.lines:,} lines, {sample.alerts:,} alert lines, {len(sample.categories)} categories")
    print(f"Alert lines by category: {flagged}")
    print(f"{args.out_dir / LOG_NAME}  sha256 {sample.log_sha256}")
    print(f"{args.out_dir / LABELS_NAME}  sha256 {sample.labels_sha256}")


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
