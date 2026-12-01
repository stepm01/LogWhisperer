"""Lines per time bucket for the timeline (US-5-T-1)."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from opensearchpy import OpenSearchException
from pydantic import BaseModel

from app.search.histogram import (
    Histogram,
    parse_group_by,
    parse_interval,
    read_histogram,
)
from app.search.queries import LogFilters, parse_block_ids, parse_time_filter

router = APIRouter()
HistogramReader = Callable[[str, LogFilters, str | None], Histogram]


class HistogramBucket(BaseModel):
    """Lines starting in one bucket; `total` is the sum of `levels`.

    `flagged` counts flagged blocks whose first line is in the bucket; it ignores
    the text, level and block filters (US-5-T-6).
    """

    start: str
    total: int
    levels: dict[str, int] | None = None  # by level (the default)
    groups: dict[str, int] | None = None  # by component or event ID, with "other" (US-9-T-1)
    flagged: int


class HistogramResponse(BaseModel):
    """The bucket size used and the buckets, oldest first."""

    interval: str
    group_by: str | None = None  # "component" or "event_id"; left out for the default
    buckets: list[HistogramBucket]


def get_histogram_reader() -> HistogramReader:
    """Provide histogram retrieval through a dependency that tests can override."""
    return read_histogram


# exclude_none keeps the default response exactly as before: no group_by or groups keys.
@router.get("/api/logs/histogram", response_model=HistogramResponse, response_model_exclude_none=True)
def logs_histogram(
    file_id: str,
    reader: Annotated[HistogramReader, Depends(get_histogram_reader)],
    interval: str | None = None,
    q: str | None = None,
    level: Annotated[list[str] | None, Query()] = None,
    start: str | None = None,
    end: str | None = None,
    block_id: Annotated[list[str] | None, Query()] = None,
    group_by: str | None = None,
) -> HistogramResponse:
    """Count matching lines per UTC time bucket, with the same filters as /api/logs.

    Without `interval`, the server picks the smallest one giving at most 200 buckets.
    `group_by` is `level` (the default), `component` or `event_id`: the last two
    split each bucket into its 10 largest groups plus `other` (US-9-T-1).
    """
    try:
        chosen = parse_interval(interval)
        grouped = parse_group_by(group_by)
        filters = LogFilters(
            q=q,
            level=tuple(level or []),
            start=parse_time_filter(start, "start"),
            end=parse_time_filter(end, "end"),
            block_ids=parse_block_ids(block_id),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        # The reader only sees group_by when it is used, so a reader written before
        # US-9-T-1 keeps working.
        extra = {"group_by": grouped} if grouped else {}
        histogram = reader(file_id, filters, chosen, **extra)
    except (OpenSearchException, RuntimeError) as exc:
        raise HTTPException(status_code=500) from exc
    return HistogramResponse(
        interval=histogram.interval,
        group_by=histogram.group_by,
        buckets=[HistogramBucket(**bucket) for bucket in histogram.buckets],
    )
