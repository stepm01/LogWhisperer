"""US-8-T-1: BGL field parsing and one-time upload format selection."""

from datetime import datetime
from pathlib import Path

import pytest

from app.parsing import detect_format, parse_bgl_line, parser_for

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "bgl_mixed.log"
BGL_LINE = (
    "1117838570 2005.06.03 R02-M1-N0-C:J12-U11 "
    "2005-06-03-15.42.50.675872 R02-M1-N0-C:J12-U11 RAS KERNEL INFO "
    "instruction cache parity error corrected"
)
HDFS_LINE = "081109 203615 148 INFO dfs.DataNode: Receiving block blk_42"


def test_US_8_T_1_AC1_parses_every_bgl_field_and_node_unit() -> None:
    parsed = parse_bgl_line(BGL_LINE + "\r\n", 7)

    assert parsed.line_no == 7
    assert parsed.timestamp == datetime(2005, 6, 3, 15, 42, 50, 675872)
    assert parsed.pid is None
    assert parsed.level == "INFO"
    assert parsed.component == "KERNEL"
    assert parsed.message == "instruction cache parity error corrected"
    assert parsed.raw == BGL_LINE
    assert parsed.parsed is True
    assert parsed.block_ids == ["bgl_node_R02-M1-N0-C:J12-U11"]
    assert parsed.event_id == "B77"


def test_US_8_T_1_AC2_ignores_loghub_label_outside_raw() -> None:
    unlabeled = parse_bgl_line(BGL_LINE, 1)
    labeled = parse_bgl_line(f"KERNMNTF {BGL_LINE}", 1)

    assert labeled.model_copy(update={"raw": unlabeled.raw}) == unlabeled
    assert labeled.raw == f"KERNMNTF {BGL_LINE}"
    assert "KERNMNTF" not in (labeled.message or "")
    assert "KERNMNTF" not in labeled.block_ids


@pytest.mark.parametrize(
    "line",
    [
        "not a BGL log line",
        BGL_LINE.replace("2005.06.03", "2005.06.04", 1),
        BGL_LINE.replace("R02-M1-N0-C:J12-U11", "lowercase-node", 1),
        BGL_LINE.replace(" INFO ", " DEBUG "),
    ],
)
def test_US_8_T_1_AC2_malformed_bgl_lines_keep_only_raw(line: str) -> None:
    parsed = parse_bgl_line(line + "\n", 9)

    assert parsed.parsed is False
    assert parsed.raw == line
    assert parsed.line_no == 9
    assert parsed.timestamp is None
    assert parsed.pid is None
    assert parsed.level is None
    assert parsed.component is None
    assert parsed.message is None
    assert parsed.block_ids == []
    assert parsed.event_id is None


def test_US_8_T_1_AC2_mixed_fixture_preserves_order_labels_and_levels() -> None:
    with FIXTURE_PATH.open(encoding="utf-8", newline="") as fixture:
        parsed = [
            parse_bgl_line(raw, line_no)
            for line_no, raw in enumerate(fixture, start=1)
        ]

    assert [line.line_no for line in parsed] == [1, 2, 3, 4, 5]
    assert [line.parsed for line in parsed] == [True, True, False, False, True]
    assert [line.level for line in parsed] == [
        "INFO",
        "FATAL",
        None,
        None,
        "WARNING",
    ]
    assert parsed[1].raw.startswith("APPREAD ")
    assert parsed[1].message == "ciod: failed to read message prefix"


@pytest.mark.parametrize(
    "level", ["INFO", "WARNING", "SEVERE", "ERROR", "FATAL", "FAILURE"]
)
def test_US_8_T_1_AC1_accepts_every_contract_level(level: str) -> None:
    parsed = parse_bgl_line(BGL_LINE.replace(" INFO ", f" {level} "), 1)

    assert parsed.parsed is True
    assert parsed.level == level


def test_US_8_T_1_AC3_detects_majority_from_first_twenty_nonblank_lines() -> None:
    lines = ["\n", "bad\n", f"- {BGL_LINE}\n", BGL_LINE, HDFS_LINE]

    assert detect_format(lines) == "bgl"


def test_US_8_T_1_AC3_tie_or_no_match_is_unknown() -> None:
    assert detect_format([HDFS_LINE, BGL_LINE]) == "unknown"
    assert detect_format(["", "bad line"]) == "unknown"


def test_US_8_T_1_AC3_ignores_nonblank_lines_after_probe_limit() -> None:
    lines = [f"bad {number}" for number in range(20)] + [BGL_LINE]

    assert detect_format(lines) == "unknown"


def test_US_8_T_1_AC3_unknown_parser_preserves_every_line_unparsed() -> None:
    parsed = parser_for("unknown")(HDFS_LINE + "\n", 4)

    assert parsed.parsed is False
    assert parsed.raw == HDFS_LINE
    assert parsed.line_no == 4
