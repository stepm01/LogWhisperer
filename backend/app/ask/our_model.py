"""Write the query with our fine-tuned model instead of the API model (US-10-T-3, #152).

Our model (run ``query-lora-qwen25-coder-1p5b-v1`` from #151) was trained on
exactly the messages the API model gets: the app's ``SYSTEM_PROMPT`` and
``user_message(question, context)``. It answers with a ``GeneratedQuery`` JSON
object. It runs in its own process (``training/serve_query_model.py``), which
speaks the OpenAI chat-completions protocol, so the backend needs no model
libraries. Its reply goes through the same ``check_generated`` guardrails as the
API model's, so an unsafe query is rejected and never runs.
"""

import json
import os
import urllib.error
import urllib.request
from typing import Any

from pydantic import ValidationError

from app.ask.context import FileContext
from app.ask.prompt import SYSTEM_PROMPT, user_message
from app.ask.query_agent import (
    GeneratedQuery,
    LLMUnavailableError,
    QueryResult,
    check_generated,
)

DEFAULT_QUERY_MODEL_URL = "http://localhost:8001"
DEFAULT_QUERY_MODEL_NAME = "query-lora-qwen25-coder-1p5b-v1"
MAX_NEW_TOKENS = 512
TIMEOUT_SECONDS = 120


def our_model_name() -> str:
    """The name reported for our model: QUERY_MODEL_NAME if set, else the #151 run."""
    return os.environ.get("QUERY_MODEL_NAME") or DEFAULT_QUERY_MODEL_NAME


class OurModelClient:
    """Minimal client for an OpenAI-compatible ``/v1/chat/completions`` server."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = TIMEOUT_SECONDS,
    ) -> None:
        url = base_url or os.environ.get("QUERY_MODEL_URL") or DEFAULT_QUERY_MODEL_URL
        self.base_url = url.rstrip("/")
        self.model = model or our_model_name()
        self.timeout = timeout

    def complete(self, messages: list[dict[str, str]]) -> tuple[str, int, int]:
        """Return the reply text and the prompt and completion token counts.

        Raises LLMUnavailableError when the server can't be reached, times out,
        returns an HTTP error or a reply without a message.
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": MAX_NEW_TOKENS,
            "temperature": 0,
        }
        request = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body: dict[str, Any] = json.load(response)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            raise LLMUnavailableError("Our model is unavailable.") from error
        try:
            text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise LLMUnavailableError("Our model returned no message.") from error
        usage = body.get("usage") or {}
        return (
            str(text or ""),
            int(usage.get("prompt_tokens") or 0),
            int(usage.get("completion_tokens") or 0),
        )


def get_our_model_client() -> OurModelClient:
    """FastAPI dependency for ``"model": "ours"``; tests swap in a fake."""
    return OurModelClient()


def parse_reply(text: str) -> GeneratedQuery | None:
    """The reply as a GeneratedQuery, or None. Text around the JSON object is ignored."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        return GeneratedQuery.model_validate_json(text[start : end + 1])
    except (ValidationError, ValueError):
        return None


def generate_query_with_our_model(
    question: str,
    file_id: str,
    context: FileContext,
    client: OurModelClient,
) -> QueryResult:
    """Ask our model for a query about one file and check it with the guardrails.

    Raises ValueError for an empty question and LLMUnavailableError when our
    model's server fails. A reply that isn't a query, or a query that breaks a
    guardrail, comes back as an "unsupported" result with a reason.
    """
    if not question.strip():
        raise ValueError("Question is empty.")
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message(question, context)},
    ]
    text, input_tokens, output_tokens = client.complete(messages)
    usage = {"model": client.model, "input_tokens": input_tokens, "output_tokens": output_tokens}
    generated = parse_reply(text)
    if generated is None:
        return QueryResult(
            status="unsupported", explanation="Our model's reply wasn't a query.", **usage
        )
    return check_generated(generated, file_id, **usage)
