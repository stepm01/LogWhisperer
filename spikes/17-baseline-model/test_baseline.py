"""Tests for the HDFS baseline spike."""

import numpy as np
import pandas as pd

from baseline import (
    SPLIT_PERCENTAGES,
    EventMatcher,
    build_split,
    count_events,
    scores_at,
    split_part,
    template_to_pattern,
)

# Same format as Loghub's preprocessed/HDFS.log_templates.csv.
TEMPLATES = [
    ("E1", "[*]Receiving block[*]src:[*]dest:[*]"),
    ("E2", "[*]BLOCK* NameSystem[*]allocateBlock:[*]"),
    ("E3", "[*]PacketResponder[*]for block[*]terminating[*]"),
    ("E4", "[*]Served block[*]to[*]"),
]


def test_template_pattern_escapes_regex_characters() -> None:
    pattern = template_to_pattern("[*]BLOCK* NameSystem[*]allocateBlock:[*]")
    assert pattern == r".*?BLOCK\*\ NameSystem.*?allocateBlock:.*?"


def test_matcher_maps_messages_to_events() -> None:
    matcher = EventMatcher(TEMPLATES)
    assert matcher.match("Receiving block blk_1 src: /10.0.0.1:1 dest: /10.0.0.2:2") == "E1"
    assert matcher.match("BLOCK* NameSystem.allocateBlock: /tmp/a.jar. blk_-2") == "E2"
    assert matcher.match("PacketResponder 1 for block blk_3 terminating") == "E3"
    assert matcher.match("something else entirely") is None
    assert matcher.event_ids == ["E1", "E2", "E3", "E4"]


def test_count_events_groups_by_block_and_skips_bad_lines() -> None:
    lines = [
        (
            "081109 203518 143 INFO dfs.DataNode$DataXceiver: "
            "Receiving block blk_1 src: /10.0.0.1:1 dest: /10.0.0.2:2"
        ),
        (
            "081109 203519 145 INFO dfs.DataNode$PacketResponder: "
            "PacketResponder 1 for block blk_1 terminating"
        ),
        (
            "081109 203519 145 INFO dfs.DataNode$PacketResponder: "
            "PacketResponder 2 for block blk_1 terminating"
        ),
        (
            "081109 203520 146 INFO dfs.DataNode$DataXceiver: "
            "10.0.0.1:50010 Served block blk_-2 to /10.0.0.3"
        ),
        "not an HDFS line",
        "081109 203521 147 WARN dfs.DataNode: unknown message about blk_1",
    ]
    events = count_events(lines, EventMatcher(TEMPLATES))

    assert events.block_ids == ["blk_-2", "blk_1"]
    assert events.counts.tolist() == [[0, 0, 0, 1], [1, 0, 2, 0]]
    assert (events.lines_total, events.lines_unparsed, events.lines_unmatched) == (6, 1, 1)


def test_split_is_deterministic_and_roughly_60_20_20() -> None:
    block_ids = [f"blk_{n}" for n in range(20_000)]
    assert [split_part(b) for b in block_ids[:50]] == [split_part(b) for b in block_ids[:50]]
    assert split_part("blk_7", seed=1) in SPLIT_PERCENTAGES

    labels = pd.Series(np.zeros(len(block_ids), dtype=int), index=block_ids)
    summary, parts = build_split(labels)
    shares = {part: len(ids) / len(block_ids) for part, ids in parts.items()}
    assert abs(shares["train"] - 0.6) < 0.02
    assert abs(shares["validation"] - 0.2) < 0.02
    assert abs(shares["test"] - 0.2) < 0.02
    assert sum(info["blocks"] for info in summary["parts"].values()) == len(block_ids)


def test_scores_for_anomaly_class() -> None:
    result = scores_at(np.array([1, 1, 0, 0]), np.array([True, False, True, False]))
    assert (result.precision, result.recall, result.f1) == (0.5, 0.5, 0.5)
