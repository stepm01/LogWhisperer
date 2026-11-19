"""Paginated anomaly scores for the Unusual blocks panel (#63)."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from opensearchpy import OpenSearchException
from pydantic import BaseModel

from app.search.anomalies import read_anomalies

router = APIRouter()
AnomalyReader = Callable[[str, int, int, bool], tuple[int, str, list[dict[str, Any]]]]


class AnomalyBlock(BaseModel):
    """The frontend's exact item shape; higher scores mean more unusual blocks."""

    block_id: str
    score: float
    flagged: bool
    first_line: int
    last_line: int
    line_count: int
    first_timestamp: datetime | None = None  # None for blocks without a time or stored earlier
    last_timestamp: datetime | None = None


class AnomaliesResponse(BaseModel):
    """A page of scored blocks, with the exact matching count and model name."""

    total: int
    page: int
    page_size: int
    model: str
    items: list[AnomalyBlock]


def get_anomaly_reader() -> AnomalyReader:
    """Provide retrieval through a dependency so tests need no OpenSearch."""
    return read_anomalies


@router.get("/api/anomalies", response_model=AnomaliesResponse)
def list_anomalies(
    file_id: str,
    reader: Annotated[AnomalyReader, Depends(get_anomaly_reader)],
    flagged_only: bool = True,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AnomaliesResponse:
    """Return stored scores, ordered by score descending then block ID ascending."""
    try:
        total, model, items = reader(file_id, page, page_size, flagged_only)
    except (OpenSearchException, RuntimeError) as exc:
        raise HTTPException(status_code=500) from exc
    return AnomaliesResponse(
        total=total, page=page, page_size=page_size, model=model, items=items
    )
