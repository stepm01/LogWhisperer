"""US-8-T-2: canonical BGL IDs, parameter handling and parser integration."""

import csv
import hashlib
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

import pytest

from app.parsing import BglEventMatcher, EventMatcher, parse_bgl_line, parse_line
from app.parsing import bgl as bgl_parser
from app.parsing.bgl_templates import BGL_TEMPLATES

BGL_PREFIX = (
    "1117838570 2005.06.03 R02-M1-N0-C:J12-U11 "
    "2005-06-03-15.42.50.675872 R02-M1-N0-C:J12-U11 RAS KERNEL INFO "
)
REFERENCE_MESSAGES = [
    ("B1", "23 ddr error(s) detected and corrected on rank 2, symbol 8 over 1 seconds"),
    (
        "B8",
        "2 torus receiver x+ input pipe error(s) (dcr 0x400) detected and corrected",
    ),
    ("B18", "CE sym 13, at 0x0a3f, mask 0xff"),
    (
        "B19",
        "ciod: cpu 2 at treeaddr R02-M1-N0-C:J12-U11 sent unrecognized message 0x77",
    ),
    (
        "B25",
        "ciod: Error loading /opt/jobs/prog.bin: invalid or missing program image, Exec format error",
    ),
    (
        "B30",
        "ciod: Error reading message prefix on CioStream socket to 10.1.2.3:7000, Connection reset by peer",
    ),
    (
        "B31",
        "ciod: Error reading message prefix on CioStream socket to 10.1.2.3:7000, Connection timed out",
    ),
    (
        "B32",
        "ciod: Error reading message prefix on CioStream socket to 10.1.2.3:7000, Link has been severed",
    ),
    ("B53", "data store interrupt caused by dcbf.........0xfee"),
    ("B54", "data store interrupt caused by icbi.........0xfaa"),
    ("B77", "instruction cache parity error corrected"),
    ("B98", "program interrupt"),
    ("B101", "program interrupt: illegal instruction......0x01"),
    ("B102", "program interrupt: imprecise exception......0x02"),
    ("B103", "program interrupt: privileged instruction...0x03"),
    ("B104", "program interrupt: trap instruction.........0x04"),
    ("B105", "program interrupt: unimplemented operation..0x05"),
    ("B111", "rts: kernel terminated for reason timeout"),
    (
        "B112",
        "rts: kernel terminated for reason timeout: bad message header: invalid cpu, type=7, cpu=2, index=3, total=4",
    ),
]


@pytest.fixture(scope="module")
def matcher() -> BglEventMatcher:
    return BglEventMatcher()


def test_US_8_T_2_AC1_catalog_has_120_disjoint_stable_event_columns(
    matcher: BglEventMatcher,
) -> None:
    expected = {f"B{number}" for number in range(1, 121)}

    assert len(BGL_TEMPLATES) == len(expected)
    assert {event_id for event_id, _ in BGL_TEMPLATES} == expected
    assert matcher.event_ids == sorted(expected)
    assert BglEventMatcher().event_ids == matcher.event_ids
    assert not expected.intersection(EventMatcher().event_ids)


@pytest.mark.parametrize("event_id,message", REFERENCE_MESSAGES)
def test_US_8_T_2_AC2_AC3_AC7_independent_messages_keep_their_canonical_ids(
    matcher: BglEventMatcher, event_id: str, message: str
) -> None:
    # Expected messages/IDs are independent fixtures, not generated from templates.
    assert matcher.match(message) == event_id


@pytest.mark.parametrize(
    "message",
    [
        "1 torus receiver x+ input pipe error(s) (dcr 0x01) detected and corrected",
        "999 torus receiver x+ input pipe error(s) (dcr 0xff) detected and corrected",
    ],
)
def test_US_8_T_2_AC2_parameter_changes_preserve_literal_event_identity(
    matcher: BglEventMatcher, message: str
) -> None:
    assert matcher.match(message) == "B8"
    assert matcher.match(message.replace("x+", "xx")) is None
    assert matcher.match(message.replace("error(s)", "errors")) is None


@pytest.mark.parametrize(
    "message",
    [
        "",
        " \t",
        "unknown BGL failure",
        "prefix program interrupt",
        "program interrupt suffix",
    ],
)
def test_US_8_T_2_AC3_unknown_or_partial_messages_are_not_guessed(
    matcher: BglEventMatcher, message: str
) -> None:
    assert matcher.match(message) is None


def test_US_8_T_2_AC4_labels_never_change_the_assigned_id() -> None:
    raw = BGL_PREFIX + "instruction cache parity error corrected"
    plain = parse_bgl_line(raw, 1)

    assert plain.event_id == "B77"
    for label in ("-", "APPREAD", "KERNMNTF"):
        labeled = parse_bgl_line(f"{label} {raw}", 1)
        assert labeled.event_id == "B77"
        assert labeled.raw == f"{label} {raw}"
        assert labeled.model_copy(update={"raw": plain.raw}) == plain


def test_US_8_T_2_AC4_unmatched_parsed_and_malformed_lines_keep_none() -> None:
    raw = BGL_PREFIX + "previously unseen diagnostic"
    unmatched = parse_bgl_line(raw, 8)
    malformed = parse_bgl_line("not a log line\r\n", 9)

    assert unmatched.parsed is True
    assert unmatched.event_id is None
    assert unmatched.message == "previously unseen diagnostic"
    assert unmatched.block_ids == ["bgl_node_R02-M1-N0-C:J12-U11"]
    assert malformed.parsed is False
    assert malformed.event_id is None
    assert malformed.raw == "not a log line"
    assert malformed.line_no == 9


def test_US_8_T_2_AC5_parser_reuses_matcher_and_preserves_every_other_field(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    constructor = Mock(side_effect=AssertionError("Do not compile another matcher"))
    monkeypatch.setattr(bgl_parser, "BglEventMatcher", constructor)
    for number in (7, 8):
        raw = BGL_PREFIX + "instruction cache parity error corrected"
        parsed = parse_bgl_line(raw + "\r\n", number)
        assert parsed.model_dump() == {
            "line_no": number,
            "timestamp": datetime(2005, 6, 3, 15, 42, 50, 675872),
            "pid": None,
            "level": "INFO",
            "component": "KERNEL",
            "message": "instruction cache parity error corrected",
            "raw": raw,
            "parsed": True,
            "block_ids": ["bgl_node_R02-M1-N0-C:J12-U11"],
            "event_id": "B77",
        }
    constructor.assert_not_called()


def test_US_8_T_2_AC6_hdfs_keeps_its_existing_namespace() -> None:
    hdfs = parse_line(
        "081109 203615 148 INFO dfs.DataNode: PacketResponder 1 for block blk_1 terminating",
        1,
    )
    assert hdfs.event_id == "E11"
    assert hdfs.block_ids == ["blk_1"]
    assert EventMatcher().event_ids == sorted(f"E{number}" for number in range(1, 30))


def test_US_8_T_2_AC7_optional_pinned_sample_reports_coverage_and_id_agreement() -> (
    None
):
    root = Path(__file__).resolve().parents[2] / "data" / "samples" / "bgl_2k"
    raw_path = root / "BGL_2k.log"
    structured_path = root / "BGL_2k.log_structured.csv"
    if not raw_path.exists() or not structured_path.exists():
        pytest.skip("Optional pinned BGL_2k data is not installed; no download in CI")
    assert (
        hashlib.sha256(raw_path.read_bytes()).hexdigest()
        == "2a819ea540909db682005c9cf948387a40729b5c2e9f19d430e29ce704825496"
    )
    assert (
        hashlib.sha256(structured_path.read_bytes()).hexdigest()
        == "3fe74103c0b02a28514534e2a47257a3f770135ca61afd425bbd3b9d6a31fe26"
    )
    with structured_path.open(newline="") as file:
        expected = list(csv.DictReader(file))
    parsed = [
        parse_bgl_line(line, number)
        for number, line in enumerate(raw_path.read_text().splitlines(), 1)
    ]
    assert len(parsed) == len(expected) == 2000
    parsed_count = sum(line.parsed for line in parsed)
    matched_count = sum(line.event_id is not None for line in parsed)
    correct_count = sum(
        line.event_id == f"B{row['EventId'][1:]}"
        for line, row in zip(parsed, expected, strict=True)
    )
    print(
        f"BGL_2k: parsed={parsed_count}/2000, matched={matched_count}/{parsed_count}, canonical_ids={correct_count}/2000"
    )
    assert parsed_count == matched_count == correct_count == 2000
