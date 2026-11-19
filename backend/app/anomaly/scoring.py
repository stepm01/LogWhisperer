"""Group an upload's lines by block and score each block."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.anomaly.model import AnomalyModel
from app.models import ParsedLine


@dataclass(frozen=True)
class BlockResult:
    """One scored block, as stored in the ``anomalies`` index."""

    block_id: str
    score: float
    flagged: bool
    first_line: int
    last_line: int
    line_count: int
    model: str
    first_timestamp: datetime | None = None  # first and last line that has a time
    last_timestamp: datetime | None = None


def score_blocks(lines: Sequence[ParsedLine], model: AnomalyModel) -> list[BlockResult]:
    """Score every block mentioned in ``lines``, in order of first appearance.

    A block's events are its lines' ``event_id`` values in ``line_no`` order. A
    line naming several blocks counts for each of them. Lines with no event ID
    still count towards ``line_count`` and the line range, but add no event.
    ``first_timestamp``/``last_timestamp`` come from the lowest and highest
    ``line_no`` that has a timestamp; unparsed lines are skipped.
    """
    spans: dict[str, list[int]] = {}  # block_id -> [first_line, last_line, line_count]
    sequences: dict[str, list[str]] = {}
    times: dict[str, list[datetime | None]] = {}  # block_id -> [first, last]
    for line in sorted(lines, key=lambda line: line.line_no):
        for block_id in dict.fromkeys(line.block_ids):
            if block_id not in spans:
                spans[block_id] = [line.line_no, line.line_no, 0]
                sequences[block_id] = []
                times[block_id] = [None, None]
            spans[block_id][1] = line.line_no
            spans[block_id][2] += 1
            if line.event_id is not None:
                sequences[block_id].append(line.event_id)
            if line.timestamp is not None:
                if times[block_id][0] is None:
                    times[block_id][0] = line.timestamp
                times[block_id][1] = line.timestamp

    if not spans:
        return []
    scores = model.score(list(sequences.values()))
    if len(scores) != len(spans):
        raise RuntimeError(f"Model returned {len(scores)} scores for {len(spans)} blocks.")
    return [
        BlockResult(
            block_id=block_id,
            score=score.score,
            flagged=score.flagged,
            first_line=first_line,
            last_line=last_line,
            line_count=line_count,
            model=model.name,
            first_timestamp=times[block_id][0],
            last_timestamp=times[block_id][1],
        )
        for (block_id, (first_line, last_line, line_count)), score in zip(
            spans.items(), scores, strict=True
        )
    ]
