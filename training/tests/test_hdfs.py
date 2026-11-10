"""Tests for hdfs.py on a few made-up HDFS lines; no dataset needed."""

import io
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic")  # the backend parser needs it

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import hdfs

LINES = [
    "081109 203518 143 INFO dfs.DataNode$DataXceiver: Receiving block blk_1 src: /a dest: /b\n",
    "081109 203519 145 INFO dfs.DataNode$DataXceiver: Receiving block blk_-2 src: /a dest: /b\n",
    "081109 203520 147 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_1 terminating\n",
    "not a log line at all\n",
    "081109 203521 147 INFO dfs.DataNode: Something no template describes blk_1\n",
    "081109 203522 150 INFO dfs.FSDataset: Deleting block blk_-2 file /data/blk_-2\n",
]


@pytest.fixture
def sequences() -> hdfs.Sequences:
    return hdfs.build_sequences(LINES)


def number(event_id: str) -> int:
    return hdfs.EVENT_IDS.index(event_id) + 1


# The Loghub events in LINES: E5 receiving, E11 terminating, E21 deleting.
RECEIVING, TERMINATING, DELETING = number("E5"), number("E11"), number("E21")


def test_sequences_keep_log_order_per_block(sequences: hdfs.Sequences) -> None:
    by_block = {block: sequences.of(i).tolist() for i, block in enumerate(sequences.block_ids)}
    assert by_block == {"blk_1": [RECEIVING, TERMINATING], "blk_-2": [RECEIVING, DELETING]}


def test_events_are_numbered_from_one(sequences: hdfs.Sequences) -> None:
    assert len(sequences.event_ids) == 29
    assert sequences.event_ids == hdfs.EVENT_IDS
    assert 0 not in sequences.events.tolist()


def test_event_numbers_match_the_backend_matcher() -> None:
    # The saved model's numbering depends on this order; it must not change silently.
    assert hdfs.EVENT_IDS[:3] == ["E1", "E10", "E11"]
    assert hdfs.EVENT_IDS[-1] == "E9"


def test_a_block_named_twice_on_one_line_counts_once(sequences: hdfs.Sequences) -> None:
    # "Deleting block blk_-2 file /data/blk_-2" names blk_-2 twice
    assert sequences.of(sequences.index()["blk_-2"]).tolist().count(DELETING) == 1


def test_load_labels() -> None:
    labels = hdfs.load_labels(io.StringIO("BlockId,Label\nblk_1,Normal\nblk_2,Anomaly\n"))
    assert labels == {"blk_1": 0, "blk_2": 1}


def test_hdfs_v1_split_rule_is_deterministic() -> None:
    assert hdfs.hdfs_v1_part("blk_1") == hdfs.hdfs_v1_part("blk_1")
    assert {hdfs.hdfs_v1_part(f"blk_{i}") for i in range(200)} == {"train", "validation", "test"}


def test_split_blocks_checks_the_split_file(tmp_path: Path) -> None:
    labels = {f"blk_{i}": 0 for i in range(50)}
    parts = {"train": [], "validation": [], "test": []}
    for block in labels:
        parts[hdfs.hdfs_v1_part(block)].append(block)
    split = {
        "name": "hdfs_v1",
        "seed": 42,
        "parts": {p: {"sha256_of_sorted_ids": hdfs.ids_checksum(ids)} for p, ids in parts.items()},
    }
    split_file = tmp_path / "hdfs_v1.json"
    split_file.write_text(json.dumps(split))
    assert hdfs.split_blocks(split_file, labels) == parts

    with pytest.raises(SystemExit, match="don't match"):
        hdfs.split_blocks(split_file, {**labels, "blk_extra": 1})


def test_other_splits_are_refused_for_now(tmp_path: Path) -> None:
    split_file = tmp_path / "hdfs_v2.json"
    split_file.write_text(json.dumps({"name": "hdfs_v2", "seed": 42, "parts": {}}))
    with pytest.raises(SystemExit, match="only hdfs_v1"):
        hdfs.split_blocks(split_file, {})
