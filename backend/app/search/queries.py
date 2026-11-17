"""Pure query construction shared by log retrieval requests."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import TypeAdapter

_DATE_TIME = TypeAdapter(datetime)
_BLOCK_ID = re.compile(r"blk_-?\d+")
MAX_BLOCK_IDS = 200


@dataclass(frozen=True)
class LogFilters:
    """Immutable filter values shared by counting and page retrieval."""

    q: str | None = None
    level: tuple[str, ...] = ()
    start: datetime | None = None
    end: datetime | None = None
    block_ids: tuple[str, ...] = ()


def parse_time_filter(value: str | None, name: str) -> datetime | None:
    """Parse an ISO date-time as UTC; date-only values are not date-times."""
    if value is None:
        return None
    try:
        if not any(separator in value for separator in ("T", "t", " ")):
            raise ValueError("Missing time component")
        parsed = _DATE_TIME.validate_python(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be an ISO 8601 date-time.") from exc


def parse_block_ids(values: list[str] | None) -> tuple[str, ...]:
    """Validate repeated block_id values; at most MAX_BLOCK_IDS, each blk_<number>."""
    if not values:
        return ()
    if len(values) > MAX_BLOCK_IDS:
        raise ValueError(f"At most {MAX_BLOCK_IDS} block IDs are allowed.")
    if not all(_BLOCK_ID.fullmatch(value) for value in values):
        raise ValueError("block_id must look like blk_123.")
    return tuple(values)


def build_logs_query(
    file_id: str, filters: LogFilters = LogFilters()
) -> dict[str, Any]:
    """AND file, text, level, block, and inclusive time constraints without doing I/O."""
    clauses: dict[str, Any] = {
        "filter": [{"term": {"file_id": file_id}}],
    }
    if filters.q and filters.q.strip():
        clauses["must"] = [
            {"multi_match": {"query": filters.q.strip(), "fields": ["message", "raw"]}}
        ]
    if filters.level:
        clauses["filter"].append({"terms": {"level": list(filters.level)}})
    if filters.block_ids:
        # A terms clause matches lines that mention any of the blocks.
        clauses["filter"].append({"terms": {"block_ids": list(filters.block_ids)}})
    bounds = {}
    if filters.start is not None:
        bounds["gte"] = filters.start.isoformat()
    if filters.end is not None:
        bounds["lte"] = filters.end.isoformat()
    if bounds:
        clauses["filter"].append({"range": {"timestamp": bounds}})
    return {
        "query": {"bool": clauses},
        "sort": [{"line_no": "asc"}],
        "track_total_hits": True,
    }
