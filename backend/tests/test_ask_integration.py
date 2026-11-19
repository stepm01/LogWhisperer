"""US-4-T-7: exercise the real ask pipeline with fake external services.

The lower-level query, guard, answer and endpoint suites cover their own edge
cases. These tests lock in how those pieces compose without an Anthropic key or
an OpenSearch service.
"""

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import ask as ask_module
from app.api.ask import get_context_reader
from app.ask import FileContext, get_llm_client
from app.ask.answer_agent import AnswerSentence, GeneratedAnswer
from app.ask.query_agent import GeneratedQuery
from app.main import app

FILE_ID = "file-a"
QUESTION = "What happened to this block?"
COMPLETE = {"timed_out": False, "_shards": {"failed": 0}}


def model_response(parsed_output: Any, *, input_tokens: int, output_tokens: int):
    return SimpleNamespace(
        stop_reason="end_turn",
        parsed_output=parsed_output,
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        ),
    )


def generated_query(
    query: str,
    *,
    answer_type: str = "lines",
) -> SimpleNamespace:
    return model_response(
        GeneratedQuery(
            status="ok",
            answer_type=answer_type,
            query_json=query,
            explanation="Uses the matching log lines.",
        ),
        input_tokens=11,
        output_tokens=7,
    )


class FakeLLM:
    """Return canned structured outputs in the order the real pipeline asks."""

    def __init__(self, *responses: SimpleNamespace, error: Exception | None = None):
        self.responses = list(responses)
        self.error = error
        self.calls: list[dict[str, Any]] = []
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.responses.pop(0)


class FakeSearch:
    """Return canned complete searches and record the exact guarded bodies."""

    def __init__(self, *responses: dict[str, Any]):
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.closed = False

    def search(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return self.responses.pop(0)

    def close(self) -> None:
        self.closed = True


@dataclass
class AskHarness:
    client: TestClient
    llm: FakeLLM
    search: FakeSearch


def search_response(*hits: dict[str, Any]) -> dict[str, Any]:
    return {
        **COMPLETE,
        "hits": {
            "total": {"value": len(hits), "relation": "eq"},
            "hits": list(hits),
        },
    }


def log_hit(line_no: int) -> dict[str, Any]:
    return {
        "_source": {
            "file_id": FILE_ID,
            "line_no": line_no,
            "timestamp": "2008-11-09T20:36:15",
            "pid": 148,
            "level": "ERROR",
            "component": "dfs.DataNode",
            "message": "Verification failed for blk_-42",
            "raw": (
                "081109 203615 148 ERROR dfs.DataNode: "
                "Verification failed for blk_-42"
            ),
            "parsed": True,
            "block_ids": ["blk_-42"],
            "event_id": None,
        }
    }


@pytest.fixture
def ask_api(monkeypatch: pytest.MonkeyPatch):
    harnesses: list[AskHarness] = []

    def start(llm: FakeLLM, search: FakeSearch) -> AskHarness:
        app.dependency_overrides[get_llm_client] = lambda: llm
        app.dependency_overrides[get_context_reader] = lambda: (
            lambda _file_id: FileContext(lines_total=1)
        )
        monkeypatch.setattr(ask_module, "get_client", lambda: search)
        client = TestClient(app)
        harness = AskHarness(client, llm, search)
        harnesses.append(harness)
        return harness

    yield start

    for harness in harnesses:
        harness.client.close()
    for dependency in (get_llm_client, get_context_reader):
        app.dependency_overrides.pop(dependency, None)


def post(harness: AskHarness) -> httpx.Response:
    return harness.client.post(
        "/api/ask",
        json={"file_id": FILE_ID, "question": QUESTION},
    )


def test_US_4_T_7_real_pipeline_returns_a_cited_answer_scoped_to_the_file(
    ask_api,
) -> None:
    llm = FakeLLM(
        generated_query('{"query":{"term":{"level":"ERROR"}},"size":20}'),
        model_response(
            GeneratedAnswer(
                sentences=[
                    AnswerSentence(text="The block failed verification", line_nos=[3])
                ]
            ),
            input_tokens=5,
            output_tokens=3,
        ),
    )
    harness = ask_api(llm, FakeSearch(search_response(log_hit(3))))

    response = post(harness)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["answer"] == "The block failed verification (lines 3)."
    assert [line["line_no"] for line in body["lines"]] == [3]
    assert body["usage"] == {"input_tokens": 16, "output_tokens": 10}
    assert body["query"]["query"] == {
        "bool": {
            "filter": [{"term": {"file_id": FILE_ID}}],
            "must": [{"term": {"level": "ERROR"}}],
        }
    }
    assert harness.search.calls[0]["body"] == body["query"]
    assert len(llm.calls) == 2
    assert harness.search.closed


def test_US_4_T_7_query_without_file_id_gets_server_scope_and_exact_zero_is_answered(
    ask_api,
) -> None:
    llm = FakeLLM(
        generated_query(
            '{"query":{"term":{"level":"ERROR"}},"size":0}',
            answer_type="count",
        )
    )
    harness = ask_api(llm, FakeSearch(search_response()))

    response = post(harness)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["answer"] == "There are 0 matching log lines."
    assert body["lines"] == []
    assert body["query"]["query"]["bool"]["filter"] == [
        {"term": {"file_id": FILE_ID}}
    ]
    assert len(llm.calls) == 1  # Exact zero needs no answer-model call.
    assert harness.search.closed


def test_US_4_T_7_empty_line_results_return_i_dont_know_without_an_answer_call(
    ask_api,
) -> None:
    llm = FakeLLM(generated_query('{"query":{"match_all":{}},"size":20}'))
    harness = ask_api(llm, FakeSearch(search_response()))

    response = post(harness)

    assert response.status_code == 200
    assert response.json()["status"] == "no_match"
    assert response.json()["answer"] == "I don't know."
    assert len(llm.calls) == 1
    assert harness.search.closed


@pytest.mark.parametrize(
    ("query", "reason"),
    [
        ("{not json", "wasn't valid JSON"),
        ('{"query":{"script":{"script":"1"}}}', "Scripts are not allowed"),
        ('{"_source":["raw"],"size":20}', "Only query, aggs, size and sort"),
        (
            '{"query":{"term":{"file_id":"someone-else"}},"size":20}',
            "must not use file_id",
        ),
    ],
)
def test_US_4_T_7_bad_or_unsafe_model_queries_are_unsupported_without_search(
    ask_api,
    query: str,
    reason: str,
) -> None:
    harness = ask_api(FakeLLM(generated_query(query)), FakeSearch())

    response = post(harness)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unsupported"
    assert reason in body["answer"]
    assert body["query"] is None
    assert body["lines"] == []
    assert harness.search.calls == []
    assert harness.search.closed


def test_US_4_T_7_query_model_failure_is_a_502_without_search(ask_api) -> None:
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    llm = FakeLLM(error=anthropic.APIConnectionError(request=request))
    harness = ask_api(llm, FakeSearch())

    response = post(harness)

    assert response.status_code == 502
    assert response.json() == {"detail": "The language model is unavailable."}
    assert harness.search.calls == []
    assert harness.search.closed
