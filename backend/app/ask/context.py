"""Facts about one uploaded file that the model needs to write a query."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from opensearchpy import NotFoundError

from app.search.client import get_client
from app.search.mapping import INDEX_NAME


@dataclass(frozen=True)
class FileContext:
    """Size, time range and level counts of one file (timestamps in UTC)."""

    lines_total: int
    first_timestamp: datetime | None = None
    last_timestamp: datetime | None = None
    level_counts: dict[str, int] = field(default_factory=dict)


def get_file_context(file_id: str) -> FileContext:
    """Read the file's line count, first and last timestamp and levels in one search.

    Spike #16 showed the time range is essential: "3:00 am" only works if the
    model knows which day the file covers. An unknown file gives zero lines.
    """
    client = get_client()
    try:
        response = client.search(
            index=INDEX_NAME,
            body={
                "query": {"term": {"file_id": file_id}},
                "size": 0,
                "track_total_hits": True,
                "aggs": {
                    "first": {"min": {"field": "timestamp"}},
                    "last": {"max": {"field": "timestamp"}},
                    "levels": {"terms": {"field": "level", "size": 20}},
                },
            },
        )
    except NotFoundError:
        return FileContext(lines_total=0)
    finally:
        client.close()

    aggs = response["aggregations"]
    return FileContext(
        lines_total=response["hits"]["total"]["value"],
        first_timestamp=_to_datetime(aggs["first"]),
        last_timestamp=_to_datetime(aggs["last"]),
        level_counts={b["key"]: b["doc_count"] for b in aggs["levels"]["buckets"]},
    )


def _to_datetime(aggregation: dict[str, Any]) -> datetime | None:
    """min/max on a date field return epoch milliseconds, or None for no values."""
    millis = aggregation.get("value")
    return None if millis is None else datetime.fromtimestamp(millis / 1000, UTC)
