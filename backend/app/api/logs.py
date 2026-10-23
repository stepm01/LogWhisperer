"""Paginated log browsing endpoint."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from opensearchpy import OpenSearchException
from pydantic import BaseModel

from app.models import LogLine
from app.search.retrieval import read_logs

router = APIRouter()
LogReader = Callable[[str, int, int], tuple[int, list[LogLine]]]


class LogsResponse(BaseModel):
    """One page of logs and the exact matching count."""

    total: int
    page: int
    page_size: int
    items: list[LogLine]


def get_log_reader() -> LogReader:
    """Provide log retrieval through a dependency that tests can override."""
    return read_logs


@router.get("/api/logs", response_model=LogsResponse)
def list_logs(
    file_id: str,
    reader: Annotated[LogReader, Depends(get_log_reader)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> LogsResponse:
    """Return a file's logs sorted by line number, using one-based pages."""
    try:
        total, items = reader(file_id, page, page_size)
    except (OpenSearchException, RuntimeError) as exc:
        # Keep FastAPI's default error shape and default server-error message.
        raise HTTPException(status_code=500) from exc
    return LogsResponse(total=total, page=page, page_size=page_size, items=items)
