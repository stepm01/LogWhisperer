"""Answering plain-English questions about an uploaded file (Story 4)."""

from app.ask.answer_agent import AnswerResult, generate_answer
from app.ask.context import FileContext, get_file_context
from app.ask.guard import UnsafeQueryError, guard_query
from app.ask.query_agent import (
    LLMUnavailableError,
    QueryResult,
    generate_query,
    get_llm_client,
)

__all__ = [
    "AnswerResult",
    "FileContext",
    "LLMUnavailableError",
    "QueryResult",
    "UnsafeQueryError",
    "generate_answer",
    "generate_query",
    "get_file_context",
    "get_llm_client",
    "guard_query",
]
