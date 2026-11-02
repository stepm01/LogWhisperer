"""Loghub HDFS_v1 as event sequences: one ordered list of event IDs per block.

Every line goes through the app's own parser (backend/app/parsing) and is mapped
to one of Loghub's 29 event templates, so the model sees exactly what the app
will see. The result is cached in data/processed/, because parsing 11.2M lines
takes a few minutes.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
import zipfile
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data/raw/HDFS_v1"
DATA_ZIP = REPO_ROOT / "data/raw/HDFS_v1.zip"
CACHE = REPO_ROOT / "data/processed/hdfs_v1_event_sequences.npz"

for path in (REPO_ROOT / "backend", REPO_ROOT / "spikes/17-baseline-model"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.parsing import parse_line  # noqa: E402

# TODO(#59): import EventMatcher from app.parsing once it moves into the backend.
# The spike's matcher uses the same 29 Loghub templates and reproduces Loghub's
# event matrix exactly, so the event IDs won't change.
from baseline import EventMatcher  # noqa: E402


@dataclass(frozen=True)
class Sequences:
    """Event sequences for every block, stored flat.

    Block ``i`` has events ``events[offsets[i]:offsets[i + 1]]``, in log order.
    Events are numbered 1..len(event_ids); 0 is left free for padding.
    """

    block_ids: list[str]
    event_ids: list[str]
    events: np.ndarray
    offsets: np.ndarray

    def of(self, index: int) -> np.ndarray:
        return self.events[self.offsets[index] : self.offsets[index + 1]]

    def index(self) -> dict[str, int]:
        return {block_id: i for i, block_id in enumerate(self.block_ids)}


@contextmanager
def open_member(name: str, data_dir: Path = DATA_DIR, data_zip: Path = DATA_ZIP) -> Iterator[IO[str]]:
    """Open a file from the unzipped dataset, or straight from the zip if it isn't unzipped."""
    if (data_dir / name).is_file():
        with (data_dir / name).open(encoding="utf-8", errors="replace") as handle:
            yield handle
    elif data_zip.is_file():
        with zipfile.ZipFile(data_zip) as archive, archive.open(name) as raw:
            yield io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
    else:
        raise FileNotFoundError(
            f"Need {data_dir / name} or {data_zip}. Download HDFS_v1.zip from "
            "https://zenodo.org/records/8196385 into data/raw/ (see training/README.md)."
        )


def load_templates(handle: IO[str]) -> list[tuple[str, str]]:
    """Read ``(event_id, template)`` pairs from Loghub's HDFS template CSV."""
    return [(row["EventId"], row["EventTemplate"]) for row in csv.DictReader(handle)]


def load_labels(handle: IO[str]) -> dict[str, int]:
    """Loghub's labels: 1 for an anomalous block, 0 for a normal one."""
    return {row["BlockId"]: int(row["Label"] == "Anomaly") for row in csv.DictReader(handle)}


def build_sequences(log_lines: Iterable[str], matcher: EventMatcher) -> Sequences:
    """Collect each block's events in log order. A line naming several blocks counts for each."""
    number = {event_id: i + 1 for i, event_id in enumerate(matcher.event_ids)}
    per_block: dict[str, list[int]] = {}
    for line_no, line in enumerate(log_lines, start=1):
        parsed = parse_line(line, line_no)
        if not parsed.parsed:
            continue
        event_id = matcher.match(parsed.message or "")
        if event_id is None:
            continue
        for block_id in dict.fromkeys(parsed.block_ids):  # unique, order kept
            per_block.setdefault(block_id, []).append(number[event_id])

    block_ids = sorted(per_block)
    lengths = np.array([len(per_block[b]) for b in block_ids], dtype=np.int64)
    offsets = np.concatenate([[0], np.cumsum(lengths)]).astype(np.int64)
    events = (
        np.concatenate([np.array(per_block[b], dtype=np.int8) for b in block_ids])
        if block_ids
        else np.zeros(0, dtype=np.int8)
    )
    return Sequences(block_ids, list(matcher.event_ids), events, offsets)


def load_sequences(cache: Path = CACHE) -> Sequences:
    """Parse HDFS.log into per-block sequences, or reuse the cache."""
    if cache.is_file():
        stored = np.load(cache, allow_pickle=False)
        return Sequences(
            stored["block_ids"].tolist(), stored["event_ids"].tolist(), stored["events"], stored["offsets"]
        )
    with open_member("preprocessed/HDFS.log_templates.csv") as handle:
        matcher = EventMatcher(load_templates(handle))
    with open_member("HDFS.log") as handle:
        sequences = build_sequences(handle, matcher)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        cache,
        block_ids=np.array(sequences.block_ids),
        event_ids=np.array(sequences.event_ids),
        events=sequences.events,
        offsets=sequences.offsets,
    )
    return sequences


# --- Splits -------------------------------------------------------------------


def hdfs_v1_part(block_id: str, seed: int = 42) -> str:
    """The rule in training/splits/hdfs_v1.json: a seeded hash of the block ID."""
    digest = hashlib.sha256(f"{seed}:{block_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") % 100
    return "train" if bucket < 60 else "validation" if bucket < 80 else "test"


def ids_checksum(block_ids: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(sorted(block_ids)).encode()).hexdigest()


def split_blocks(split_file: Path, labels: dict[str, int]) -> dict[str, list[str]]:
    """Assign every labelled block to train/validation/test and check the split file's checksums."""
    split = json.loads(split_file.read_text())
    if split["name"] != "hdfs_v1":
        # TODO(#60): read hdfs_v2 (chronological) once its format is merged.
        raise SystemExit(f"Split {split['name']!r} isn't supported yet; only hdfs_v1.")
    parts: dict[str, list[str]] = {"train": [], "validation": [], "test": []}
    for block_id in labels:
        parts[hdfs_v1_part(block_id, split["seed"])].append(block_id)
    for part, ids in parts.items():
        expected = split["parts"][part]["sha256_of_sorted_ids"]
        if ids_checksum(ids) != expected:
            raise SystemExit(f"{part} blocks don't match {split_file}; is this the same dataset?")
    return parts
