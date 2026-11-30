"""Ask a question about an uploaded file in plain English (#69)."""

import time
from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal

import anthropic
from fastapi import APIRouter, Depends, HTTPException
from opensearchpy import OpenSearch, OpenSearchException
from pydantic import BaseModel

from app.ask import (
    FileContext,
    LLMUnavailableError,
    OurModelClient,
    generate_answer,
    generate_query,
    generate_query_with_our_model,
    get_file_context,
    get_llm_client,
    get_our_model_client,
)
from app.ask.answer_agent import UNKNOWN_ANSWER
from app.ask.query_agent import llm_model
from app.models import LogLine
from app.search.client import get_client

router = APIRouter()
ContextReader = Callable[[str], FileContext]


QUERY_MODELS = ("api", "ours")


class AskRequest(BaseModel):
    file_id: str
    question: str
    # Which model writes the query (US-10-T-3): "api" (default) or "ours".
    # Checked in the handler so an invalid value gets the contract's 400, not a 422.
    model: str = "api"


class Usage(BaseModel):
    """Tokens spent on the query step and the answer step together."""

    input_tokens: int
    output_tokens: int


class AskResponse(BaseModel):
    status: Literal["answered", "no_match", "unsupported"]
    answer: str
    query: dict[str, Any] | None
    lines: list[LogLine]
    model: str
    usage: Usage
    took_ms: int


def get_context_reader() -> ContextReader:
    """Provide the file context reader through a dependency so tests need no OpenSearch."""
    return get_file_context


def get_answer_search_client() -> Iterator[OpenSearch]:
    """One search client per request, closed once the response is sent."""
    client = get_client()
    try:
        yield client
    finally:
        client.close()


@router.post("/api/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    llm: Annotated[anthropic.Anthropic, Depends(get_llm_client)],
    read_context: Annotated[ContextReader, Depends(get_context_reader)],
    search_client: Annotated[OpenSearch, Depends(get_answer_search_client)],
    our_model: Annotated[OurModelClient, Depends(get_our_model_client)],
) -> AskResponse:
    """Turn the question into a guarded query, run it, and answer with cited lines.

    With ``"model": "ours"`` our fine-tuned model writes the query; the same
    guardrails apply and the API model still writes the answer sentences.
    """
    if request.model not in QUERY_MODELS:
        raise HTTPException(status_code=400, detail="model must be api or ours.")
    # Checked here, not by catching ValueError: UnsafeQueryError is a ValueError too.
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question is empty.")
    ours = request.model == "ours"

    started = time.perf_counter()
    try:
        context = read_context(request.file_id)
        if context.lines_total == 0:
            return AskResponse(
                status="no_match",
                answer=UNKNOWN_ANSWER,
                query=None,
                lines=[],
                model=our_model.model if ours else llm_model(),
                usage=Usage(input_tokens=0, output_tokens=0),
                took_ms=_elapsed_ms(started),
            )
        if ours:
            query_result = generate_query_with_our_model(
                request.question, request.file_id, context, our_model
            )
        else:
            query_result = generate_query(request.question, request.file_id, context, llm)
        result = generate_answer(
            request.question,
            request.file_id,
            query_result,
            llm,
            search_client=search_client,
            answer_model=llm_model() if ours else None,
        )
    except LLMUnavailableError as exc:
        raise HTTPException(
            status_code=502, detail="The language model is unavailable."
        ) from exc
    except (ValueError, RuntimeError, OpenSearchException) as exc:
        # Unsafe queries, search failures and incomplete results: never guess an answer.
        raise HTTPException(status_code=500) from exc

    return AskResponse(
        status=result.status,
        answer=result.answer,
        query=result.query,
        lines=result.lines,
        model=result.model,
        usage=Usage(input_tokens=result.input_tokens, output_tokens=result.output_tokens),
        took_ms=_elapsed_ms(started),
    )


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
