"""Turn a plain-English question into a guarded OpenSearch query with Claude (#67).

The model only proposes a query; ``guard_query`` decides what runs. The
model comes from ``LLM_MODEL`` (default Claude Haiku 5.5, chosen in spike #16)
and the key from ``ANTHROPIC_API_KEY``.
"""

import json
import os
from typing import Any, Literal

import anthropic
from pydantic import BaseModel

from app.ask.context import FileContext
from app.ask.guard import UnsafeQueryError, guard_query
from app.ask.prompt import SYSTEM_PROMPT, user_message

DEFAULT_MODEL = "claude-haiku-5-5"
MAX_TOKENS = 16_000

AnswerType = Literal["count", "lines", "aggregation"]


class LLMUnavailableError(RuntimeError):
    """The language model couldn't be reached or returned an API error."""


class GeneratedQuery(BaseModel):
    """What the model returns (structured output)."""

    status: Literal["ok", "unsupported"]
    answer_type: AnswerType | None
    query_json: str
    explanation: str


class QueryResult(BaseModel):
    """A validated query ready to run, or the reason the question is unsupported.

    When ``status`` is "ok", ``body`` goes straight to OpenSearch's search on
    the ``logs`` index and ``answer_type`` says how to read the response:
    the hit total ("count"), the hits ("lines") or ``aggregations``.
    """

    status: Literal["ok", "unsupported"]
    answer_type: AnswerType | None = None
    body: dict[str, Any] | None = None
    explanation: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


def llm_model() -> str:
    """The model to use: LLM_MODEL if set, else DEFAULT_MODEL."""
    return os.environ.get("LLM_MODEL") or DEFAULT_MODEL


def get_llm_client() -> anthropic.Anthropic:
    """FastAPI dependency for the ask endpoint (#69); tests swap in a fake."""
    return anthropic.Anthropic()


def generate_query(
    question: str,
    file_id: str,
    context: FileContext,
    client: anthropic.Anthropic,
    model: str | None = None,
) -> QueryResult:
    """Ask the model for a query about one file and check it with the guardrails.

    Raises ValueError for an empty question and LLMUnavailableError when the
    API call fails. Everything else, including a refusal or a query that breaks
    a guardrail, comes back as an "unsupported" result with a reason.
    """
    if not question.strip():
        raise ValueError("Question is empty.")
    model = model or llm_model()

    try:
        response = client.messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_message(question, context)}],
            output_format=GeneratedQuery,
        )
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as error:
        raise LLMUnavailableError("The language model is unavailable.") from error

    usage = {
        "model": model,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }

    if response.stop_reason == "refusal":
        return QueryResult(
            status="unsupported",
            explanation="The language model declined to answer this question.",
            **usage,
        )
    if response.stop_reason == "max_tokens":
        return QueryResult(
            status="unsupported", explanation="The language model's answer was cut off.", **usage
        )
    generated = response.parsed_output
    if generated is None:
        return QueryResult(
            status="unsupported", explanation="The language model returned no answer.", **usage
        )
    return check_generated(generated, file_id, **usage)


def check_generated(
    generated: GeneratedQuery,
    file_id: str,
    *,
    model: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> QueryResult:
    """Turn a model's proposed query into a QueryResult, applying the guardrails.

    Shared by the API model and our fine-tuned model (US-10-T-3), so whichever
    model wrote the query, the same checks decide what runs.
    """
    usage = {"model": model, "input_tokens": input_tokens, "output_tokens": output_tokens}

    def unsupported(reason: str) -> QueryResult:
        return QueryResult(status="unsupported", explanation=reason, **usage)

    if generated.status == "unsupported":
        return unsupported(generated.explanation)
    if generated.answer_type is None:
        return unsupported("The language model didn't say what kind of answer to give.")

    try:
        body = guard_query(json.loads(generated.query_json), file_id)
    except json.JSONDecodeError:
        return unsupported("The generated query wasn't valid JSON.")
    except UnsafeQueryError as error:
        return unsupported(f"The generated query was rejected: {error}")

    return QueryResult(
        status="ok",
        answer_type=generated.answer_type,
        body=body,
        explanation=generated.explanation,
        **usage,
    )
