"""Tests for the BGL grouping and template-comparison spike."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from run_experiment import (
    BglRecord,
    fixed_time_units,
    load_records,
    mask_message,
    node_units,
    sliding_time_units,
    summarize_units,
)


def record(
    line_id: int,
    minute: int,
    *,
    node: str = "R01-M0-N0",
    label: str = "-",
) -> BglRecord:
    """Build one compact record for grouping tests."""
    return BglRecord(
        line_id=line_id,
        label=label,
        timestamp=datetime(2005, 6, 3, 15, minute, tzinfo=UTC),
        node=node,
        message=f"message {line_id}",
        event_id=f"E{line_id}",
        event_template="message <*>",
    )


def test_fixed_windows_cover_each_line_once_and_use_any_alert_label() -> None:
    records = [record(1, 5), record(2, 35, label="KERN"), record(3, 59)]

    units = fixed_time_units(records, timedelta(minutes=30))
    summary = summarize_units("fixed", units, len(records))

    assert [[item.line_id for item in unit.records] for unit in units] == [
        [1],
        [2, 3],
    ]
    assert [unit.anomalous for unit in units] == [False, True]
    assert summary.lines_covered == 3
    assert summary.duplicate_assignments == 0


def test_sliding_windows_report_duplicate_assignments() -> None:
    records = [record(1, 5), record(2, 35), record(3, 55)]

    units = sliding_time_units(
        records, window=timedelta(hours=1), step=timedelta(minutes=30)
    )
    summary = summarize_units("sliding", units, len(records))

    assert [[item.line_id for item in unit.records] for unit in units] == [
        [1, 2, 3],
        [2, 3],
    ]
    assert summary.lines_covered == 3
    assert summary.line_assignments == 5
    assert summary.duplicate_assignments == 2


def test_node_sessions_keep_file_order_and_any_alert_label() -> None:
    records = [
        record(1, 1, node="node-b"),
        record(2, 2, node="node-a", label="APP"),
        record(3, 3, node="node-b"),
    ]

    units = node_units(records)

    assert [unit.unit_id for unit in units] == [
        "bgl_node_node-a",
        "bgl_node_node-b",
    ]
    assert [[item.line_id for item in unit.records] for unit in units] == [
        [2],
        [1, 3],
    ]
    assert [unit.anomalous for unit in units] == [True, False]


def test_mask_message_masks_only_contract_identifiers() -> None:
    message = "block blk_-42 from /10.2.3.4:50010 wrote /var/log/task-7 at 0x1f"

    assert mask_message(message) == (
        "block <*> from <*> wrote <*> at 0x1f"
    )


def test_load_records_requires_contiguous_line_order(tmp_path: Path) -> None:
    sample = tmp_path / "structured.csv"
    sample.write_text(
        "LineId,Label,Time,Node,Content,EventId,EventTemplate\n"
        "2,-,2005-06-03-15.42.50.000001,node-a,message,E1,message\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="contiguous line order"):
        load_records(sample)
