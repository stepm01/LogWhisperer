"""Lines per time bucket for the timeline (US-5-T-1)."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from opensearchpy import OpenSearchException
from pydantic import BaseModel

from app.search.histogram import Histogram, parse_interval, read_histogram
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
    levels: dict[str, int]
    flagged: int


class HistogramResponse(BaseModel):
    """The bucket size used and the buckets, oldest first."""

    interval: str
    buckets: list[HistogramBucket]


def get_histogram_reader() -> HistogramReader:
    """Provide histogram retrieval through a dependency that tests can override."""
    return read_histogram


@router.get("/api/logs/histogram", response_model=HistogramResponse)
def logs_histogram(
    file_id: str,
    reader: Annotated[HistogramReader, Depends(get_histogram_reader)],
    interval: str | None = None,
    q: str | None = None,
    level: Annotated[list[str] | None, Query()] = None,
    start: str | None = None,
    end: str | None = None,
    block_id: Annotated[list[str] | None, Query()] = None,
) -> HistogramResponse:
    """Count matching lines per UTC time bucket, with the same filters as /api/logs.

    Without `interval`, the server picks the smallest one giving at most 200 buckets.
    """
    try:
        chosen = parse_interval(interval)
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
        histogram = reader(file_id, filters, chosen)
    except (OpenSearchException, RuntimeError) as exc:
        raise HTTPException(status_code=500) from exc
    return HistogramResponse(
        interval=histogram.interval,
        buckets=[HistogramBucket(**bucket) for bucket in histogram.buckets],
    )
