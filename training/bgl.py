"""Loghub BGL as scored units, labels and the chronological ``bgl_v1`` split (#144, US-8-T-3).

The app scores one unit per node within an upload (Spike 5, #140). Training
uses the same unit: ``BGL.log`` is cut into upload-sized pieces of
``PIECE_LINES`` consecutive lines, and every node within a piece is one unit.
Each line goes through the app's own BGL parser, so a unit's events are exactly
what ``score_blocks`` would pass to the model for that node.

Loghub's first token on each line is a label: ``-`` for a normal line, else an
alert category. The parser ignores it; here it only marks a unit anomalous when
any of its lines has a label other than ``-``.

Parsing 4.7M lines takes a few minutes, so the units are cached in
``data/processed/`` (git-ignored).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LOG_FILE = REPO_ROOT / "data/raw/BGL/BGL.log"
CACHE = REPO_ROOT / "data/processed/bgl_units.json.gz"
SPLIT_FILE = REPO_ROOT / "training/splits/bgl_v1.json"

if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.parsing import BglEventMatcher, parse_bgl_line  # noqa: E402

PIECE_LINES = 100_000
NORMAL = "-"
# Event IDs in the column order of the backend's count vectors (B1, B10, B100, ...).
EVENT_IDS: list[str] = list(BglEventMatcher().event_ids)
PARTS = ("train", "validation", "test")


@dataclass(frozen=True)
class Unit:
    """One node within one piece: its ordered events and whether any line was an alert."""

    unit_id: str
    piece: int
    events: tuple[str, ...]
    anomalous: bool
    lines: int


def label_of(line: str) -> str:
    """The Loghub label: the first whitespace-separated token."""
    return line.split(maxsplit=1)[0] if line.strip() else NORMAL


def unit_id(piece: int, block_id: str) -> str:
    return f"p{piece:03d}:{block_id}"


def piece_units(piece: int, lines: Iterable[str]) -> list[Unit]:
    """Group one piece's lines into units, in order of each node's first line.

    Line numbers start at 1 within the piece, as they would in an upload. A line
    the parser can't read has no node and belongs to no unit. Lines without an
    event ID still count toward the unit and its label but add no event, as in
    the backend's ``score_blocks``.
    """
    events: dict[str, list[str]] = {}
    alerts: dict[str, bool] = {}
    counts: dict[str, int] = {}
    for line_no, line in enumerate(lines, 1):
        parsed = parse_bgl_line(line, line_no)
        if not parsed.parsed:
            continue
        anomalous = label_of(line) != NORMAL
        for block_id in dict.fromkeys(parsed.block_ids):
            if block_id not in events:
                events[block_id], alerts[block_id], counts[block_id] = [], False, 0
            if parsed.event_id is not None:
                events[block_id].append(parsed.event_id)
            alerts[block_id] = alerts[block_id] or anomalous
            counts[block_id] += 1
    return [
        Unit(unit_id(piece, block_id), piece, tuple(sequence), alerts[block_id], counts[block_id])
        for block_id, sequence in events.items()
    ]


def pieces(lines: Iterable[str], size: int = PIECE_LINES) -> Iterator[tuple[int, list[str]]]:
    """Consecutive slices of ``size`` lines, numbered from 0; the last may be shorter."""
    chunk: list[str] = []
    piece = 0
    for line in lines:
        chunk.append(line)
        if len(chunk) == size:
            yield piece, chunk
            chunk, piece = [], piece + 1
    if chunk:
        yield piece, chunk


def build_units(lines: Iterable[str], size: int = PIECE_LINES) -> list[Unit]:
    units: list[Unit] = []
    for piece, chunk in pieces(lines, size):
        units.extend(piece_units(piece, chunk))
    return units


def load_units(log_file: Path = LOG_FILE, cache: Path = CACHE) -> list[Unit]:
    """Units of the whole log, parsed once and then read from the cache."""
    if cache.is_file():
        with gzip.open(cache, "rt", encoding="utf-8") as file:
            data = json.load(file)
        if data.get("piece_lines") == PIECE_LINES and data.get("event_ids") == EVENT_IDS:
            return [
                Unit(u["id"], u["piece"], tuple(u["events"]), u["anomalous"], u["lines"])
                for u in data["units"]
            ]
    if not log_file.is_file():
        raise FileNotFoundError(
            f"{log_file} not found. Download BGL.zip as described in scripts/README.md."
        )
    print(f"Parsing {log_file} (a few minutes; cached afterwards)...")
    with log_file.open(encoding="utf-8", errors="replace") as file:
        units = build_units(file)
    cache.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(cache, "wt", encoding="utf-8") as file:
        json.dump(
            {
                "piece_lines": PIECE_LINES,
                "event_ids": EVENT_IDS,
                "units": [
                    {
                        "id": u.unit_id,
                        "piece": u.piece,
                        "events": list(u.events),
                        "anomalous": u.anomalous,
                        "lines": u.lines,
                    }
                    for u in units
                ],
            },
            file,
        )
    return units


# --- The bgl_v1 split ----------------------------------------------------------


def part_of(piece: int, total_pieces: int) -> str:
    """Earliest 60% of pieces train, next 20% validation, latest 20% test."""
    train_end = round(total_pieces * 0.6)
    validation_end = train_end + round(total_pieces * 0.2)
    if piece < train_end:
        return "train"
    if piece < validation_end:
        return "validation"
    return "test"


def ids_checksum(unit_ids: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(sorted(unit_ids)).encode()).hexdigest()


def split_units(units: Iterable[Unit], total_pieces: int) -> dict[str, list[Unit]]:
    parts: dict[str, list[Unit]] = {part: [] for part in PARTS}
    for unit in units:
        parts[part_of(unit.piece, total_pieces)].append(unit)
    return parts


def summarize_split(parts: dict[str, list[Unit]], total_pieces: int, total_lines: int) -> dict:
    """What bgl_v1.json records: pieces, line ranges, counts and checksums per part."""
    summary: dict = {
        "name": "bgl_v1",
        "dataset": "Loghub BGL (BGL.zip, MD5 4452953c470f2d95fcb32d5f6e733f7a)",
        "unit": "every parsed line of one piece with the same node (Spike 5, #140)",
        "piece_lines": PIECE_LINES,
        "total_pieces": total_pieces,
        "total_lines": total_lines,
        "rule": "pieces in file order: earliest 60% train, next 20% validation, latest 20% test",
        "parts": {},
    }
    for part in PARTS:
        indexes = [p for p in range(total_pieces) if part_of(p, total_pieces) == part]
        first, last = indexes[0], indexes[-1]
        units = parts[part]
        summary["parts"][part] = {
            "pieces": [first, last],
            "lines": [first * PIECE_LINES + 1, min((last + 1) * PIECE_LINES, total_lines)],
            "units": len(units),
            "anomalous_units": sum(unit.anomalous for unit in units),
            "sha256": ids_checksum(unit.unit_id for unit in units),
        }
    return summary


def load_bgl_v1_parts(
    units: list[Unit] | None = None, split_file: Path = SPLIT_FILE
) -> dict[str, list[Unit]]:
    """The bgl_v1 parts, checked against the saved counts and checksums."""
    saved = json.loads(split_file.read_text(encoding="utf-8"))
    units = load_units() if units is None else units
    parts = split_units(units, saved["total_pieces"])
    for part in PARTS:
        expected = saved["parts"][part]
        got = parts[part]
        if len(got) != expected["units"] or ids_checksum(u.unit_id for u in got) != expected["sha256"]:
            raise ValueError(
                f"bgl_v1 {part} part doesn't match {split_file.name}: "
                f"{len(got)} units vs {expected['units']}, or a different checksum. "
                "Check BGL.zip's MD5 and PIECE_LINES."
            )
    return parts


def main() -> None:
    """Create bgl_v1.json once (never edit it after anyone has trained on it)."""
    if SPLIT_FILE.exists():
        raise SystemExit(f"{SPLIT_FILE} exists; make a new version instead of editing it.")
    with LOG_FILE.open(encoding="utf-8", errors="replace") as file:
        total_lines = sum(1 for _ in file)
    total_pieces = -(-total_lines // PIECE_LINES)
    units = load_units()
    summary = summarize_split(split_units(units, total_pieces), total_pieces, total_lines)
    SPLIT_FILE.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary["parts"], indent=2))


if __name__ == "__main__":
    main()
