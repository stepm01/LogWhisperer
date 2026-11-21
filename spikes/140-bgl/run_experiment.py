"""Compare BGL grouping strategies and Loghub templates with Drain3."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "data/samples/bgl_2k"
DEFAULT_RAW = DEFAULT_DATA / "BGL_2k.log"
DEFAULT_STRUCTURED = DEFAULT_DATA / "BGL_2k.log_structured.csv"
DEFAULT_TEMPLATES = DEFAULT_DATA / "BGL_2k.log_templates.csv"

FIXED_WINDOW = timedelta(hours=1)
SLIDING_WINDOW = timedelta(hours=1)
SLIDING_STEP = timedelta(minutes=30)
TIME_FORMAT = "%Y-%m-%d-%H.%M.%S.%f"

BLOCK_ID = re.compile(r"\bblk_-?\d+\b")
IP_ADDRESS = re.compile(
    r"(?<![\w.])/?(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\w.])"
)
ABSOLUTE_PATH = re.compile(r"(?<!\w)/(?:[\w.\-]+/)*[\w.\-]+")


@dataclass(frozen=True)
class BglRecord:
    """One labeled row from Loghub's structured BGL sample."""

    line_id: int
    label: str
    timestamp: datetime
    node: str
    message: str
    event_id: str
    event_template: str

    @property
    def anomalous(self) -> bool:
        """A non-dash label is an alert in the BGL ground truth."""
        return self.label != "-"


@dataclass(frozen=True)
class ScoredUnit:
    """A candidate anomaly-scoring unit and its lines in file order."""

    unit_id: str
    records: tuple[BglRecord, ...]

    @property
    def anomalous(self) -> bool:
        """A unit is anomalous when any line in it is an alert."""
        return any(record.anomalous for record in self.records)


@dataclass(frozen=True)
class GroupingSummary:
    """Measurements used to compare one grouping strategy."""

    strategy: str
    units: int
    anomalous_units: int
    normal_units: int
    line_assignments: int
    lines_covered: int
    duplicate_assignments: int
    min_lines: int
    median_lines: float
    p95_lines: int
    max_lines: int
    median_span_seconds: float
    p95_span_seconds: int
    max_span_seconds: int


@dataclass(frozen=True)
class DrainSummary:
    """Drain output compared with Loghub's event assignments."""

    templates: int
    lines_assigned: int
    impure_clusters: int
    lines_in_impure_clusters: int
    split_loghub_templates: int
    lines_in_split_loghub_templates: int
    impure_examples: tuple[dict[str, Any], ...]
    top_templates: tuple[dict[str, Any], ...]


def load_records(path: Path) -> list[BglRecord]:
    """Load and validate Loghub's structured BGL rows."""
    required = {
        "LineId",
        "Label",
        "Time",
        "Node",
        "Content",
        "EventId",
        "EventTemplate",
    }
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        missing = required.difference(reader.fieldnames or ())
        if missing:
            names = ", ".join(sorted(missing))
            raise ValueError(f"Structured BGL CSV is missing columns: {names}")

        records = [
            BglRecord(
                line_id=int(row["LineId"]),
                label=row["Label"],
                timestamp=datetime.strptime(row["Time"], TIME_FORMAT).replace(
                    tzinfo=UTC
                ),
                node=row["Node"],
                message=row["Content"],
                event_id=row["EventId"],
                event_template=row["EventTemplate"],
            )
            for row in reader
        ]

    expected_ids = list(range(1, len(records) + 1))
    if [record.line_id for record in records] != expected_ids:
        raise ValueError("Structured BGL rows are not in contiguous line order.")
    return records


def load_templates(path: Path) -> dict[str, str]:
    """Load Loghub's event-ID to event-template catalog."""
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if not {"EventId", "EventTemplate"}.issubset(reader.fieldnames or ()):
            raise ValueError("Template CSV needs EventId and EventTemplate columns.")
        return {row["EventId"]: row["EventTemplate"] for row in reader}


def _floor_time(moment: datetime, interval: timedelta) -> datetime:
    seconds = int(interval.total_seconds())
    epoch = int(moment.timestamp())
    return datetime.fromtimestamp(epoch - epoch % seconds, tz=UTC)


def _time_id(prefix: str, start: datetime) -> str:
    return f"{prefix}:{start.strftime('%Y%m%dT%H%M%SZ')}"


def fixed_time_units(
    records: Iterable[BglRecord], window: timedelta = FIXED_WINDOW
) -> list[ScoredUnit]:
    """Group lines into non-overlapping UTC-aligned time windows."""
    grouped: dict[datetime, list[BglRecord]] = defaultdict(list)
    for record in records:
        grouped[_floor_time(record.timestamp, window)].append(record)
    return [
        ScoredUnit(_time_id("fixed", start), tuple(lines))
        for start, lines in sorted(grouped.items())
    ]


def sliding_time_units(
    records: Iterable[BglRecord],
    window: timedelta = SLIDING_WINDOW,
    step: timedelta = SLIDING_STEP,
) -> list[ScoredUnit]:
    """Group lines into overlapping time windows, omitting empty windows."""
    ordered = tuple(records)
    if not ordered:
        return []

    start = _floor_time(min(record.timestamp for record in ordered), step)
    final = max(record.timestamp for record in ordered)
    units = []
    while start <= final:
        end = start + window
        lines = tuple(
            record for record in ordered if start <= record.timestamp < end
        )
        if lines:
            units.append(ScoredUnit(_time_id("sliding", start), lines))
        start += step
    return units


def node_units(records: Iterable[BglRecord]) -> list[ScoredUnit]:
    """Group all lines from the same BGL node into one ordered session."""
    grouped: dict[str, list[BglRecord]] = defaultdict(list)
    for record in records:
        grouped[record.node].append(record)
    return [
        ScoredUnit(f"bgl_node_{node}", tuple(lines))
        for node, lines in sorted(grouped.items())
    ]


def _p95(values: list[int]) -> int:
    if not values:
        return 0
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def summarize_units(
    strategy: str, units: list[ScoredUnit], source_lines: int
) -> GroupingSummary:
    """Measure sizes, time spans, labels, coverage and overlap."""
    sizes = [len(unit.records) for unit in units]
    spans = [
        int(
            (
                max(record.timestamp for record in unit.records)
                - min(record.timestamp for record in unit.records)
            ).total_seconds()
        )
        for unit in units
    ]
    assigned_line_ids = {
        record.line_id for unit in units for record in unit.records
    }
    assignments = sum(sizes)
    anomalous = sum(unit.anomalous for unit in units)
    return GroupingSummary(
        strategy=strategy,
        units=len(units),
        anomalous_units=anomalous,
        normal_units=len(units) - anomalous,
        line_assignments=assignments,
        lines_covered=len(assigned_line_ids),
        duplicate_assignments=assignments - source_lines,
        min_lines=min(sizes, default=0),
        median_lines=float(median(sizes)) if sizes else 0.0,
        p95_lines=_p95(sizes),
        max_lines=max(sizes, default=0),
        median_span_seconds=float(median(spans)) if spans else 0.0,
        p95_span_seconds=_p95(spans),
        max_span_seconds=max(spans, default=0),
    )


def mask_message(message: str) -> str:
    """Mask identifiers allowed by decision §3 before Drain sees a message."""
    masked = BLOCK_ID.sub("<*>", message)
    masked = IP_ADDRESS.sub("<*>", masked)
    return ABSOLUTE_PATH.sub("<*>", masked)


def mine_with_drain(records: list[BglRecord]) -> DrainSummary:
    """Mine masked messages with the same explicit Drain3 settings as spike #15."""
    try:
        from drain3 import TemplateMiner
        from drain3.template_miner_config import TemplateMinerConfig
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Drain3 is required for --drain; install spikes/15-drain/requirements.txt"
        ) from exc

    config = TemplateMinerConfig()
    config.profiling_enabled = False
    config.drain_sim_th = 0.4
    config.drain_depth = 4
    config.drain_max_children = 100
    config.drain_max_clusters = None
    config.drain_extra_delimiters = []
    config.parametrize_numeric_tokens = True
    config.masking_instructions = []
    miner = TemplateMiner(config=config)

    cluster_to_events: dict[int, set[str]] = defaultdict(set)
    cluster_to_lines: dict[int, int] = defaultdict(int)
    event_to_clusters: dict[str, set[int]] = defaultdict(set)
    event_to_lines: dict[str, int] = defaultdict(int)

    for record in records:
        result = miner.add_log_message(mask_message(record.message))
        cluster_id = int(result["cluster_id"])
        cluster_to_events[cluster_id].add(record.event_id)
        cluster_to_lines[cluster_id] += 1
        event_to_clusters[record.event_id].add(cluster_id)
        event_to_lines[record.event_id] += 1

    impure = {
        cluster_id
        for cluster_id, event_ids in cluster_to_events.items()
        if len(event_ids) > 1
    }
    split = {
        event_id
        for event_id, cluster_ids in event_to_clusters.items()
        if len(cluster_ids) > 1
    }
    clusters_by_id = {
        cluster.cluster_id: cluster for cluster in miner.drain.clusters
    }
    impure_examples = tuple(
        {
            "cluster_id": cluster_id,
            "lines": cluster_to_lines[cluster_id],
            "loghub_events": sorted(cluster_to_events[cluster_id]),
            "template": clusters_by_id[cluster_id].get_template(),
        }
        for cluster_id in sorted(
            impure, key=lambda item: (-cluster_to_lines[item], item)
        )[:10]
    )
    top = tuple(
        {
            "cluster_id": cluster.cluster_id,
            "lines": cluster.size,
            "loghub_events": sorted(cluster_to_events[cluster.cluster_id]),
            "template": cluster.get_template(),
        }
        for cluster in sorted(
            miner.drain.clusters,
            key=lambda item: (-item.size, item.cluster_id),
        )[:10]
    )
    return DrainSummary(
        templates=len(miner.drain.clusters),
        lines_assigned=sum(cluster_to_lines.values()),
        impure_clusters=len(impure),
        lines_in_impure_clusters=sum(cluster_to_lines[item] for item in impure),
        split_loghub_templates=len(split),
        lines_in_split_loghub_templates=sum(event_to_lines[item] for item in split),
        impure_examples=impure_examples,
        top_templates=top,
    )


def sha256(path: Path) -> str:
    """Return a file checksum without loading the entire file into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def raw_line_count(path: Path) -> int:
    """Count records even when the final line has no newline character."""
    with path.open(encoding="utf-8", errors="replace") as source:
        return sum(1 for _line in source)


def build_report(
    raw_path: Path,
    structured_path: Path,
    templates_path: Path,
    *,
    with_drain: bool,
) -> dict[str, Any]:
    """Run the grouping and event-template comparisons."""
    records = load_records(structured_path)
    templates = load_templates(templates_path)
    matched = sum(
        templates.get(record.event_id) == record.event_template for record in records
    )
    grouping = [
        summarize_units("fixed_1h", fixed_time_units(records), len(records)),
        summarize_units(
            "sliding_1h_step_30m", sliding_time_units(records), len(records)
        ),
        summarize_units("per_node", node_units(records), len(records)),
    ]
    report: dict[str, Any] = {
        "inputs": {
            path.name: {"sha256": sha256(path), "bytes": path.stat().st_size}
            for path in (raw_path, structured_path, templates_path)
        },
        "sample": {
            "raw_lines": raw_line_count(raw_path),
            "structured_lines": len(records),
            "alert_lines": sum(record.anomalous for record in records),
            "normal_lines": sum(not record.anomalous for record in records),
            "nodes": len({record.node for record in records}),
            "first_timestamp": min(record.timestamp for record in records).isoformat(),
            "last_timestamp": max(record.timestamp for record in records).isoformat(),
        },
        "loghub_templates": {
            "catalog_templates": len(templates),
            "templates_used": len({record.event_id for record in records}),
            "matched_lines": matched,
            "coverage": matched / len(records),
        },
        "grouping": [asdict(summary) for summary in grouping],
    }
    if with_drain:
        report["drain"] = asdict(mine_with_drain(records))
    return report


def parse_args() -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--structured", type=Path, default=DEFAULT_STRUCTURED)
    parser.add_argument("--templates", type=Path, default=DEFAULT_TEMPLATES)
    parser.add_argument(
        "--drain", action="store_true", help="also run Drain3 on masked messages"
    )
    return parser.parse_args()


def main() -> None:
    """Print the reproducible experiment report as JSON."""
    args = parse_args()
    report = build_report(
        args.raw, args.structured, args.templates, with_drain=args.drain
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
