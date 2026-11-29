"""Anomaly models: score each block's sequence of events.

Every model takes the ordered event IDs of many blocks at once and returns one
``BlockScore`` per block, so a sequence model (the LSTM from #61) can replace
the lookup rule without changing the API or the stored documents.
"""

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.parsing import BglEventMatcher, EventMatcher

DEFAULT_MODEL_PATH = "models/baseline_lookup.json"
DEFAULT_BGL_MODEL_PATH = "models/bgl_lookup.json"
# backend/app/anomaly/model.py -> the repository root, where the exporter writes models/.
REPO_ROOT = Path(__file__).resolve().parents[3]
LOOKUP_RULE_TYPE = "lookup-rule"


class AnomalyModelUnavailableError(RuntimeError):
    """The model file is missing or unusable; scoring can't run."""


@dataclass(frozen=True)
class BlockScore:
    """How unusual one block is. Higher score = more unusual."""

    score: float
    flagged: bool


class AnomalyModel(Protocol):
    """What scoring needs from a model. ``name`` is stored with every result."""

    name: str

    def score(self, sequences: Sequence[Sequence[str]]) -> list[BlockScore]:
        """Score each block's ordered event IDs; one result per sequence, in order."""
        ...


class LookupRuleModel:
    """Flags a block whose event counts no normal training block had.

    This is the "unseen count vector" rule from Spike #17. It only recognises
    patterns it was trained on, and it judges whole blocks: a block cut short by
    an upload that starts or ends mid-block is more likely to look unseen.
    A block with no matched events has nothing to judge, so it isn't flagged.

    Two optional settings (US-8-T-6, the BGL v2 rule) change what is compared:
    ``counted_events`` limits the counts to those events, so an event never seen
    in training can't flag a block by itself, and ``count_cap`` caps each count.
    Without them (every HDFS model file) all events count and nothing is capped.
    """

    def __init__(
        self,
        name: str,
        event_ids: Sequence[str],
        normal_vectors: set[tuple[int, ...]],
        counted_events: Sequence[str] | None = None,
        count_cap: int | None = None,
    ) -> None:
        self.name = name
        self.event_ids = list(event_ids)
        counted = set(self.event_ids if counted_events is None else counted_events)
        self._column = {
            event_id: index for index, event_id in enumerate(self.event_ids) if event_id in counted
        }
        self._normal_vectors = normal_vectors
        self._cap = count_cap

    def score(self, sequences: Sequence[Sequence[str]]) -> list[BlockScore]:
        results = []
        for sequence in sequences:
            counts = [0] * len(self.event_ids)
            for event_id in sequence:
                column = self._column.get(event_id)
                if column is not None:
                    counts[column] += 1
            if self._cap is not None:
                counts = [min(count, self._cap) for count in counts]
            unseen = any(counts) and tuple(counts) not in self._normal_vectors
            results.append(BlockScore(score=1.0 if unseen else 0.0, flagged=unseen))
        return results

    @classmethod
    def load(
        cls, path: Path, expected_event_ids: Sequence[str] | None = None
    ) -> "LookupRuleModel":
        """Read a model file written by ``training/export_lookup_model.py``.

        The file's event IDs must equal ``expected_event_ids``: the HDFS
        parser's IDs by default, or ``BglEventMatcher().event_ids`` for a BGL
        model (``training/export_bgl_lookup_model.py``, US-8-T-3).
        """
        try:
            data = json.loads(path.read_text())
            if data["type"] != LOOKUP_RULE_TYPE:
                raise ValueError(f"unknown model type {data['type']!r}")
            event_ids = list(data["event_ids"])
            vectors = {tuple(int(count) for count in row) for row in data["normal_vectors"]}
            if any(len(row) != len(event_ids) for row in vectors):
                raise ValueError("a vector doesn't have one count per event ID")
            name = str(data["name"])
            counted = data.get("counted_events")
            if counted is not None:
                counted = [str(event_id) for event_id in counted]
                if not set(counted) <= set(event_ids):
                    raise ValueError("counted_events has an ID that isn't in event_ids")
            cap = data.get("count_cap")
            if cap is not None and (isinstance(cap, bool) or not isinstance(cap, int) or cap < 1):
                raise ValueError("count_cap must be a whole number of 1 or more")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise AnomalyModelUnavailableError(f"Can't read model file {path}: {exc}") from exc

        expected = (
            EventMatcher().event_ids if expected_event_ids is None else list(expected_event_ids)
        )
        if event_ids != expected:
            raise AnomalyModelUnavailableError(
                f"Model {path} was trained on different event IDs than the parser assigns."
            )
        return cls(name, event_ids, vectors, counted, cap)


@lru_cache(maxsize=2)  # one HDFS model and one BGL model
def _load_model(path: str, log_format: str = "hdfs") -> AnomalyModel:
    expected = BglEventMatcher().event_ids if log_format == "bgl" else None
    return LookupRuleModel.load(Path(path), expected)


def get_anomaly_model(log_format: str = "hdfs") -> AnomalyModel:
    """Load the model for a file format once; raise if it isn't there (US-8-T-4).

    ``"bgl"`` reads ``BGL_MODEL_PATH`` (default ``models/bgl_lookup.json``) and
    expects the BGL event IDs. Any other format reads ``MODEL_PATH`` and expects
    the HDFS ones, exactly as before. A relative path is read from the repo
    root, whatever the working directory.

    Loaded on first use, not at startup, so a missing file only affects uploads
    and not browsing or filtering. A failed load isn't cached, so adding the
    file fixes the next upload without a restart.
    """
    if log_format == "bgl":
        path = Path(os.environ.get("BGL_MODEL_PATH", DEFAULT_BGL_MODEL_PATH))
    else:
        path = Path(os.environ.get("MODEL_PATH", DEFAULT_MODEL_PATH))
    # A relative path means "from the repository root", whatever directory the server started in.
    return _load_model(str(path if path.is_absolute() else REPO_ROOT / path), log_format)
