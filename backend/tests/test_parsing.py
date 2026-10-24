"""Tests for the HDFS line parser."""

from datetime import datetime

from app.parsing import parse_line


def test_parse_normal_hdfs_line() -> None:
    raw = (
        "081109 203615 148 INFO dfs.DataNode$PacketResponder: "
        "PacketResponder 1 for block blk_38865049064139660 terminating"
    )

    parsed = parse_line(raw, line_no=1)

    assert parsed.line_no == 1
    assert parsed.timestamp == datetime(2008, 11, 9, 20, 36, 15)
    assert parsed.pid == 148
    assert parsed.level == "INFO"
    assert parsed.component == "dfs.DataNode$PacketResponder"
    assert parsed.message == (
        "PacketResponder 1 for block blk_38865049064139660 terminating"
    )
    assert parsed.raw == raw
    assert parsed.parsed is True
    assert parsed.block_ids == ["blk_38865049064139660"]


def test_parse_odd_line_strips_line_ending_and_keeps_duplicate_block_ids() -> None:
    raw = (
        "081109   203615\t19 warn dfs.FSDataset: "
        "Deleting block blk_-42 file /tmp/blk_-42:retry\r\n"
    )

    parsed = parse_line(raw, line_no=27)

    assert parsed.line_no == 27
    assert parsed.timestamp == datetime(2008, 11, 9, 20, 36, 15)
    assert parsed.pid == 19
    assert parsed.level == "WARN"
    assert parsed.component == "dfs.FSDataset"
    assert parsed.message == "Deleting block blk_-42 file /tmp/blk_-42:retry"
    assert parsed.raw == raw.rstrip("\r\n")
    assert parsed.parsed is True
    assert parsed.block_ids == ["blk_-42", "blk_-42"]


def test_parse_unparseable_line() -> None:
    raw = "this is not an HDFS log line containing blk_123\n"

    parsed = parse_line(raw, line_no=9)

    assert parsed.model_dump() == {
        "line_no": 9,
        "timestamp": None,
        "pid": None,
        "level": None,
        "component": None,
        "message": None,
        "raw": raw.rstrip("\r\n"),
        "parsed": False,
        "block_ids": [],
    }


def test_parse_line_with_invalid_timestamp_is_unparseable() -> None:
    raw = "081332 256199 1 INFO dfs.DataNode: Invalid timestamp blk_123\r\n"

    parsed = parse_line(raw, line_no=10)

    assert parsed.parsed is False
    assert parsed.raw == raw.rstrip("\r\n")
    assert parsed.timestamp is None
    assert parsed.block_ids == []
