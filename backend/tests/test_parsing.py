"""Tests for the HDFS line parser."""

from datetime import datetime
from pathlib import Path

from app.parsing import parse_line

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "hdfs_mixed.log"


def test_parse_mixed_fixture_preserves_every_line_and_field() -> None:
    with FIXTURE_PATH.open(encoding="utf-8", newline="") as fixture:
        parsed_lines = [
            parse_line(raw, line_no) for line_no, raw in enumerate(fixture, start=1)
        ]

    assert [line.line_no for line in parsed_lines] == [1, 2, 3, 4]
    assert [line.parsed for line in parsed_lines] == [True, True, False, True]
    assert [line.raw for line in parsed_lines] == [
        "081109 203615 148 INFO dfs.DataNode$PacketResponder: "
        "PacketResponder 1 for block blk_38865049064139660 terminating",
        "081109 203616 19 WARN dfs.FSDataset: Deleting block blk_-42 file /tmp/blk_-42",
        "not an HDFS log line containing blk_123",
        "081109 203617 20 ERROR dfs.DataNode: Disk failure",
    ]

    first = parsed_lines[0]
    assert first.timestamp == datetime(2008, 11, 9, 20, 36, 15)
    assert first.pid == 148
    assert first.level == "INFO"
    assert first.component == "dfs.DataNode$PacketResponder"
    assert first.message == (
        "PacketResponder 1 for block blk_38865049064139660 terminating"
    )
    assert first.block_ids == ["blk_38865049064139660"]

    warning = parsed_lines[1]
    assert warning.level == "WARN"
    assert warning.block_ids == ["blk_-42", "blk_-42"]

    unparsed = parsed_lines[2]
    assert unparsed.timestamp is None
    assert unparsed.pid is None
    assert unparsed.level is None
    assert unparsed.component is None
    assert unparsed.message is None
    assert unparsed.block_ids == []

    error = parsed_lines[3]
    assert error.level == "ERROR"
    assert error.component == "dfs.DataNode"
    assert error.message == "Disk failure"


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
