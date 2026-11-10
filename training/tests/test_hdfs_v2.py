"""Tests for the chronological hdfs_v2 split; they use a tiny made-up log, no dataset."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "training/splits"))

import hdfs_v2  # noqa: E402


def line(stamp: str, block: str) -> str:
    return f"{stamp} 1 INFO dfs.DataNode$DataXceiver: Receiving block {block} src: /10.0.0.1:1"


# Listed out of time order on purpose. blk_3 and blk_1 start in the same second, so
# only the line number and then the block ID decide their order.
LOG = [
    line("081109 100002", "blk_5"),
    line("081109 100000", "blk_3"),
    line("081109 100000", "blk_1"),
    line("081109 100001", "blk_2"),
    line("081109 100005", "blk_4"),
    line("081109 100006", "blk_1"),  # later line for blk_1: must not move its position
    "this line is not an HDFS line",
]
LABELS = {"blk_1": 0, "blk_2": 0, "blk_3": 1, "blk_4": 0, "blk_5": 1}


def test_first_lines_keeps_only_the_earliest_line_of_each_block() -> None:
    found = hdfs_v2.first_lines(LOG)

    assert found["blk_1"] == ("2008-11-09T10:00:00", 3)
    assert found["blk_5"] == ("2008-11-09T10:00:02", 1)
    assert set(found) == set(LABELS)


def test_order_is_by_time_then_line_number_then_block_id() -> None:
    first = {"blk_b": ("2008-11-09T10:00:00", 7), "blk_a": ("2008-11-09T10:00:00", 7),
             "blk_c": ("2008-11-09T10:00:00", 2), "blk_d": ("2008-11-09T09:59:59", 99)}

    assert hdfs_v2.order_blocks(first, first) == ["blk_d", "blk_c", "blk_a", "blk_b"]


def test_order_fails_loudly_for_a_labelled_block_with_no_line() -> None:
    with pytest.raises(ValueError, match="no log line"):
        hdfs_v2.order_blocks(["blk_1", "blk_missing"], {"blk_1": ("2008-11-09T10:00:00", 1)})


@pytest.mark.parametrize(
    ("size", "expected"),
    [(5, (3, 1, 1)), (10, (6, 2, 2)), (7, (4, 1, 2)), (1, (0, 0, 1)), (0, (0, 0, 0))],
)
def test_cut_sizes_use_integer_floor(size: int, expected: tuple[int, int, int]) -> None:
    parts = hdfs_v2.cut([f"b{i}" for i in range(size)])

    assert tuple(len(parts[name]) for name in hdfs_v2.PARTS) == expected


def test_cut_keeps_order_and_covers_every_block_once() -> None:
    ordered = [f"b{i}" for i in range(23)]
    parts = hdfs_v2.cut(ordered)

    assert parts["train"] + parts["validation"] + parts["test"] == ordered


def test_nothing_in_train_starts_after_anything_in_test() -> None:
    summary, parts = hdfs_v2.build_split(LABELS, hdfs_v2.first_lines(LOG))
    train, validation, test = (summary["parts"][name] for name in hdfs_v2.PARTS)

    assert parts == {"train": ["blk_3", "blk_1", "blk_2"], "validation": ["blk_5"], "test": ["blk_4"]}
    assert train["first_line_to"] <= validation["first_line_from"]
    assert validation["first_line_to"] <= test["first_line_from"]
    assert [part["blocks"] for part in (train, validation, test)] == [3, 1, 1]
    assert [part["anomalies"] for part in (train, validation, test)] == [1, 1, 0]


def test_split_is_the_same_whatever_order_the_labels_arrive_in() -> None:
    first = hdfs_v2.first_lines(LOG)
    forward, _ = hdfs_v2.build_split(LABELS, first)
    backward, _ = hdfs_v2.build_split(dict(reversed(LABELS.items())), first)

    assert forward == backward


def test_checksum_matches_the_hdfs_v1_convention() -> None:
    spike = REPO_ROOT / "spikes/17-baseline-model/baseline.py"
    spec = importlib.util.spec_from_file_location("baseline_spike", spike)
    assert spec is not None and spec.loader is not None
    pytest.importorskip("pandas")
    pytest.importorskip("sklearn")
    baseline = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = baseline  # the spike's dataclasses look themselves up here
    spec.loader.exec_module(baseline)

    ids = ["blk_-9", "blk_2", "blk_10"]
    assert hdfs_v2.ids_checksum(ids) == baseline.ids_checksum(ids)
    assert hdfs_v2.ids_checksum(ids) == hdfs_v2.ids_checksum(reversed(ids))


def test_a_changed_split_is_rejected(tmp_path: Path) -> None:
    summary, _ = hdfs_v2.build_split(LABELS, hdfs_v2.first_lines(LOG))
    saved = tmp_path / "hdfs_v2.json"

    saved.write_text(json.dumps(summary))
    hdfs_v2.check_against_saved(summary, saved)

    summary["parts"]["test"]["sha256_of_sorted_ids"] = "0" * 64
    with pytest.raises(ValueError, match="doesn't match"):
        hdfs_v2.check_against_saved(summary, saved)


def test_labels_are_read_from_the_loghub_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "anomaly_label.csv"
    csv_file.write_text("BlockId,Label\nblk_1,Normal\nblk_2,Anomaly\n")

    assert hdfs_v2.load_labels(csv_file) == {"blk_1": 0, "blk_2": 1}
