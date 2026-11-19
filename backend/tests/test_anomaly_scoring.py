"""Grouping lines into blocks and scoring them, with a fake model."""

from collections.abc import Sequence

import pytest

from app.anomaly import BlockScore, score_blocks
from app.models import ParsedLine


class RecordingModel:
    """Fake model: records what it was asked and flags blocks containing E11."""

    name = "recording"

    def __init__(self) -> None:
        self.calls: list[list[list[str]]] = []

    def score(self, sequences: Sequence[Sequence[str]]) -> list[BlockScore]:
        self.calls.append([list(s) for s in sequences])
        return [BlockScore(float("E11" in s), "E11" in s) for s in sequences]


def line(line_no: int, block_ids: list[str], event_id: str | None) -> ParsedLine:
    return ParsedLine(
        line_no=line_no,
        timestamp=None,
        pid=None,
        level=None,
        component=None,
        message=None,
        raw=f"line {line_no}",
        parsed=bool(block_ids),
        block_ids=block_ids,
        event_id=event_id,
    )


def test_each_block_gets_its_events_in_line_order_and_its_line_range() -> None:
    model = RecordingModel()
    lines = [
        line(1, ["blk_1"], "E5"),
        line(2, ["blk_2"], "E5"),
        line(3, ["blk_1"], "E6"),
        line(7, ["blk_1"], "E11"),
        line(8, ["blk_2"], "E11"),
    ]

    blocks = score_blocks(lines, model)

    assert model.calls == [[["E5", "E6", "E11"], ["E5", "E11"]]]  # one batch call
    assert [(b.block_id, b.first_line, b.last_line, b.line_count) for b in blocks] == [
        ("blk_1", 1, 7, 3),
        ("blk_2", 2, 8, 2),
    ]
    assert [(b.score, b.flagged, b.model) for b in blocks] == [(1.0, True, "recording")] * 2


def test_a_line_naming_several_blocks_counts_for_each_and_once_per_block() -> None:
    model = RecordingModel()

    blocks = score_blocks([line(1, ["blk_1", "blk_2", "blk_1"], "E5")], model)

    assert model.calls == [[["E5"], ["E5"]]]
    assert [(b.block_id, b.line_count) for b in blocks] == [("blk_1", 1), ("blk_2", 1)]


def test_lines_without_an_event_count_towards_the_range_but_add_no_event() -> None:
    model = RecordingModel()

    blocks = score_blocks(
        [line(1, ["blk_1"], "E5"), line(2, ["blk_1"], None), line(3, ["blk_1"], "E6")],
        model,
    )

    assert model.calls == [[["E5", "E6"]]]
    assert (blocks[0].first_line, blocks[0].last_line, blocks[0].line_count) == (1, 3, 3)


def test_a_block_with_only_unmatched_lines_is_still_reported() -> None:
    model = RecordingModel()

    blocks = score_blocks([line(4, ["blk_9"], None)], model)

    assert model.calls == [[[]]]
    assert [(b.block_id, b.line_count, b.flagged) for b in blocks] == [("blk_9", 1, False)]


def test_lines_are_ordered_by_line_number_not_by_input_order() -> None:
    model = RecordingModel()

    score_blocks([line(3, ["blk_1"], "E11"), line(1, ["blk_1"], "E5")], model)

    assert model.calls == [[["E5", "E11"]]]


def test_blocks_come_back_in_order_of_first_appearance() -> None:
    blocks = score_blocks(
        [line(1, ["blk_b"], "E5"), line(2, ["blk_a"], "E5")], RecordingModel()
    )

    assert [b.block_id for b in blocks] == ["blk_b", "blk_a"]


def test_no_blocks_means_no_model_call() -> None:
    model = RecordingModel()

    assert score_blocks([line(1, [], None)], model) == []
    assert score_blocks([], model) == []
    assert model.calls == []


def test_a_model_returning_the_wrong_number_of_scores_is_an_error() -> None:
    class Broken:
        name = "broken"

        def score(self, sequences: Sequence[Sequence[str]]) -> list[BlockScore]:
            return []

    with pytest.raises(RuntimeError, match="0 scores for 1 blocks"):
        score_blocks([line(1, ["blk_1"], "E5")], Broken())
