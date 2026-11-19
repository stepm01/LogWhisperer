"""HTTP endpoint for cached, cited block summaries (US-7-T-2)."""

import time
from collections.abc import Iterator
from typing import Annotated

import anthropic
from fastapi import APIRouter, Depends, HTTPException
from opensearchpy import NotFoundError, OpenSearch, OpenSearchException
from pydantic import BaseModel

from app.ask.query_agent import LLMUnavailableError, get_llm_client, llm_model
from app.ask.summary import (
    Status,
    SummaryResult,
    SummarySentence,
    check_block_id,
    fetch_block_lines,
    summarize_block,
)
from app.search.client import get_client
from app.search.summaries import read_summary, store_summary

router = APIRouter()


class SummaryResponse(BaseModel):
    """One checked summary, read from cache or generated for this request."""

    status: Status
    sentences: list[SummarySentence]
    model: str
    took_ms: int


def get_summary_search_client() -> Iterator[OpenSearch]:
    """One search/cache client per request, closed after the response is built."""
    client = get_client()
    try:
        yield client
    finally:
        client.close()


def _response(result: SummaryResult, started: float) -> SummaryResponse:
    return SummaryResponse(
        status=result.status,
        sentences=result.sentences,
        model=result.model,
        took_ms=max(0, int((time.perf_counter() - started) * 1000)),
    )


@router.get(
    "/api/anomalies/{block_id}/summary",
    response_model=SummaryResponse,
)
def get_block_summary(
    block_id: str,
    file_id: str,
    llm: Annotated[anthropic.Anthropic, Depends(get_llm_client)],
    search: Annotated[OpenSearch, Depends(get_summary_search_client)],
) -> SummaryResponse:
    """Return one block's checked summary, caching results by configured model."""
    started = time.perf_counter()
    try:
        check_block_id(block_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    model = llm_model()
    try:
        cached = read_summary(search, file_id, block_id, model)
        if cached is not None:
            return _response(cached, started)

        try:
            lines = fetch_block_lines(search, file_id, block_id)
        except NotFoundError as exc:
            raise HTTPException(
                status_code=404, detail="Block not found in this file."
            ) from exc
        if not lines:
            raise HTTPException(status_code=404, detail="Block not found in this file.")

        result = summarize_block(block_id, lines, llm, model=model)
        store_summary(search, file_id, block_id, result)
        return _response(result, started)
    except LLMUnavailableError as exc:
        raise HTTPException(
            status_code=502, detail="The language model is unavailable."
        ) from exc
    except (OpenSearchException, RuntimeError) as exc:
        raise HTTPException(status_code=500) from exc
