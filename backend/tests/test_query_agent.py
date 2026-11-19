"""The query agent with a fake LLM client: no API key or OpenSearch needed (#67)."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.ask import context as context_module
from app.ask.context import FileContext, get_file_context
from app.ask.guard import MAX_SIZE
from app.ask.query_agent import (
    DEFAULT_MODEL,
    GeneratedQuery,
    LLMUnavailableError,
    generate_query,
)

FILE_ID = "3f2a9c"
CONTEXT = FileContext(
    lines_total=100_001,
    first_timestamp=datetime(2008, 11, 9, 20, 35, 33, tzinfo=UTC),
    last_timestamp=datetime(2008, 11, 11, 11, 13, 45, tzinfo=UTC),
    level_counts={"INFO": 96_630, "WARN": 3_371},
)
WARN_COUNT = GeneratedQuery(
    status="ok",
    answer_type="count",
    query_json=json.dumps({"query": {"term": {"level": "WARN"}}, "size": 0}),
    explanation="Counts WARN lines.",
)


class FakeClient:
    """Stands in for anthropic.Anthropic: returns one canned response or raises."""

    def __init__(self, parsed=WARN_COUNT, stop_reason="end_turn", error=None) -> None:
        self.calls: list[dict] = []
        self.messages = SimpleNamespace(parse=self._parse)
        self._response = SimpleNamespace(
            stop_reason=stop_reason,
            parsed_output=parsed,
            usage=SimpleNamespace(input_tokens=1200, output_tokens=250),
        )
        self._error = error

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._response


def ask(client: FakeClient, question: str = "How many warnings are there?", **kwargs):
    return generate_query(question, FILE_ID, CONTEXT, client, **kwargs)


def generated(
    query, status="ok", answer_type="lines", explanation="Does it."
) -> GeneratedQuery:
    query_json = query if isinstance(query, str) else json.dumps(query)
    return GeneratedQuery(
        status=status,
        answer_type=answer_type,
        query_json=query_json,
        explanation=explanation,
    )


def test_returns_a_guarded_query() -> None:
    result = ask(FakeClient())

    assert result.status == "ok"
    assert result.answer_type == "count"
    assert result.body["query"]["bool"]["filter"] == [{"term": {"file_id": FILE_ID}}]
    assert result.body["query"]["bool"]["must"] == [{"term": {"level": "WARN"}}]
    assert result.explanation == "Counts WARN lines."
    assert (result.input_tokens, result.output_tokens) == (1200, 250)


def test_sends_the_prompt_file_context_and_question() -> None:
    client = FakeClient()

    ask(client, "  How many warnings between 3 and 4 am?  ")

    call = client.calls[0]
    assert call["output_format"] is GeneratedQuery
    assert '"block_ids"' in call["system"]
    assert '"file_id"' not in call["system"]  # the app adds that filter itself
    content = call["messages"][0]["content"]
    assert "2008-11-09T20:35:33 to 2008-11-11T11:13:45 UTC" in content
    assert "WARN 3,371" in content
    assert content.endswith("Question: How many warnings between 3 and 4 am?")


def test_model_defaults_to_haiku_5_5(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_MODEL", raising=False)
    client = FakeClient()

    assert ask(client).model == DEFAULT_MODEL == "claude-haiku-5-5"
    assert client.calls[0]["model"] == "claude-haiku-5-5"


def test_llm_model_env_var_picks_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-4-5")
    client = FakeClient()

    assert ask(client).model == "claude-haiku-4-5"
    assert client.calls[0]["model"] == "claude-haiku-4-5"


def test_explicit_model_wins_over_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-4-5")

    assert ask(FakeClient(), model="claude-sonnet-5-5").model == "claude-sonnet-5-5"


def test_caps_a_huge_size_from_the_model() -> None:
    client = FakeClient(parsed=generated({"query": {"match_all": {}}, "size": 100_000}))

    assert ask(client).body["size"] == MAX_SIZE


def test_model_says_unsupported() -> None:
    client = FakeClient(
        parsed=generated(
            "{}",
            status="unsupported",
            answer_type=None,
            explanation="No CPU data in logs.",
        )
    )

    result = ask(client, "What was the CPU usage?")

    assert (result.status, result.explanation, result.body) == (
        "unsupported",
        "No CPU data in logs.",
        None,
    )


@pytest.mark.parametrize(
    ("client", "reason"),
    [
        (FakeClient(stop_reason="refusal", parsed=None), "declined"),
        (FakeClient(stop_reason="max_tokens", parsed=None), "cut off"),
        (FakeClient(parsed=None), "no answer"),
        (FakeClient(parsed=generated({"size": 0}, answer_type=None)), "kind of answer"),
        (FakeClient(parsed=generated("{not json")), "valid JSON"),
        (
            FakeClient(parsed=generated({"query": {"script": {"script": "1"}}})),
            "rejected: Scripts are not allowed",
        ),
        (
            FakeClient(parsed=generated({"query": {"term": {"file_id": "other"}}})),
            "rejected: The query must not use file_id",
        ),
    ],
)
def test_problems_become_unsupported_with_a_reason(
    client: FakeClient, reason: str
) -> None:
    result = ask(client)

    assert result.status == "unsupported"
    assert result.body is None
    assert reason in result.explanation


def test_empty_question_is_rejected_before_calling_the_model() -> None:
    client = FakeClient()

    with pytest.raises(ValueError, match="Question is empty"):
        ask(client, "   ")
    assert client.calls == []


REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(
    "error",
    [
        anthropic.APIConnectionError(request=REQUEST),
        anthropic.RateLimitError(
            "rate limited", response=httpx.Response(429, request=REQUEST), body=None
        ),
        anthropic.InternalServerError(
            "overloaded", response=httpx.Response(529, request=REQUEST), body=None
        ),
        anthropic.AuthenticationError(
            "bad key", response=httpx.Response(401, request=REQUEST), body=None
        ),
    ],
)
def test_api_failures_raise_llm_unavailable(error: Exception) -> None:
    with pytest.raises(LLMUnavailableError, match="The language model is unavailable"):
        ask(FakeClient(error=error))


class FakeSearchClient:
    def __init__(self, response=None, error=None) -> None:
        self.response, self.error, self.closed, self.body = response, error, False, None

    def search(self, index: str, body: dict) -> dict:
        self.body = body
        if self.error is not None:
            raise self.error
        return self.response

    def close(self) -> None:
        self.closed = True


def test_file_context_reads_count_time_range_and_levels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeSearchClient(
        {
            "hits": {"total": {"value": 100_001}},
            "aggregations": {
                "first": {"value": 1226262933000.0},
                "last": {"value": 1226402025000.0},
                "levels": {
                    "buckets": [
                        {"key": "INFO", "doc_count": 96_630},
                        {"key": "WARN", "doc_count": 3_371},
                    ]
                },
            },
        }
    )
    monkeypatch.setattr(context_module, "get_client", lambda: fake)

    assert get_file_context(FILE_ID) == CONTEXT
    assert fake.body["query"] == {"term": {"file_id": FILE_ID}}
    assert fake.closed


def test_file_context_for_an_empty_file(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeSearchClient(
        {
            "hits": {"total": {"value": 0}},
            "aggregations": {
                "first": {"value": None},
                "last": {"value": None},
                "levels": {"buckets": []},
            },
        }
    )
    monkeypatch.setattr(context_module, "get_client", lambda: fake)

    assert get_file_context("unknown") == FileContext(lines_total=0)


def test_file_context_before_any_upload(monkeypatch: pytest.MonkeyPatch) -> None:
    from opensearchpy import NotFoundError

    fake = FakeSearchClient(error=NotFoundError(404, "index_not_found_exception", {}))
    monkeypatch.setattr(context_module, "get_client", lambda: fake)

    assert get_file_context(FILE_ID) == FileContext(lines_total=0)
    assert fake.closed
