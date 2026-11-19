"""POST /api/ask (US-4-T-4): both steps and the search are replaced by fakes."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError as SearchConnectionError

from app.api import ask as ask_module
from app.api.ask import get_context_reader
from app.ask import (
    AnswerResult,
    FileContext,
    LLMUnavailableError,
    QueryResult,
    UnsafeQueryError,
    get_llm_client,
)
from app.main import app
from app.models import LogLine

FILE_ID = "file-a"
QUESTION = "How many ERROR lines are there?"
OK_QUERY = QueryResult(
    status="ok",
    answer_type="count",
    body={"query": {"term": {"file_id": FILE_ID}}},
    explanation="",
    model="fake-model",
    input_tokens=11,
    output_tokens=7,
)
UNSUPPORTED_QUERY = QueryResult(
    status="unsupported",
    explanation="That question needs data the file doesn't have.",
    model="fake-model",
    input_tokens=5,
    output_tokens=3,
)


def log_line(line_no: int) -> LogLine:
    return LogLine(
        file_id=FILE_ID,
        line_no=line_no,
        timestamp=datetime(2008, 11, 9, 20, 36, 15),
        pid=148,
        level="ERROR",
        component="dfs.DataNode",
        message=f"error {line_no}",
        raw=f"081109 203615 148 ERROR dfs.DataNode: error {line_no}\n",
        parsed=True,
        block_ids=["blk_-42"],
    )


ANSWERED = AnswerResult(
    status="answered",
    answer="There are 2 ERROR lines (lines 3, 8).",
    query={"query": {"term": {"file_id": FILE_ID}}},
    lines=[log_line(3), log_line(8)],
    model="fake-model",
    input_tokens=40,
    output_tokens=12,
)


@dataclass
class Fakes:
    client: TestClient
    llm: Mock
    context: Mock
    search: Mock
    generate_query: Mock = field(default_factory=Mock)
    generate_answer: Mock = field(default_factory=Mock)


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> Iterator[Fakes]:
    llm, search = Mock(name="llm"), Mock(name="search")
    context = Mock(return_value=FileContext(lines_total=100))
    query_step = Mock(return_value=OK_QUERY)
    answer_step = Mock(return_value=ANSWERED)
    monkeypatch.setattr(ask_module, "generate_query", query_step)
    monkeypatch.setattr(ask_module, "generate_answer", answer_step)

    # The real get_answer_search_client runs; only the client it creates is fake.
    monkeypatch.setattr(ask_module, "get_client", lambda: search)
    app.dependency_overrides[get_llm_client] = lambda: llm
    app.dependency_overrides[get_context_reader] = lambda: context
    try:
        with TestClient(app) as client:
            yield Fakes(client, llm, context, search, query_step, answer_step)
    finally:
        for dependency in (get_llm_client, get_context_reader):
            app.dependency_overrides.pop(dependency, None)


def ask(fakes: Fakes, **body: object):
    return fakes.client.post(
        "/api/ask", json={"file_id": FILE_ID, "question": QUESTION} | body
    )


def test_US_4_T_4_returns_the_answer_with_usage_and_timing(fakes: Fakes) -> None:
    response = ask(fakes)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "status", "answer", "query", "lines", "model", "usage", "took_ms"
    }
    assert body["status"] == "answered"
    assert body["answer"] == ANSWERED.answer
    assert body["query"] == ANSWERED.query
    assert [line["line_no"] for line in body["lines"]] == [3, 8]
    assert body["lines"][0]["file_id"] == FILE_ID
    assert body["model"] == "fake-model"
    assert body["usage"] == {"input_tokens": 40, "output_tokens": 12}
    assert isinstance(body["took_ms"], int) and body["took_ms"] >= 0
    fakes.generate_query.assert_called_once()
    assert fakes.generate_query.call_args.args[:2] == (QUESTION, FILE_ID)
    assert fakes.generate_answer.call_args.args[:3] == (QUESTION, FILE_ID, OK_QUERY)
    assert fakes.generate_answer.call_args.kwargs["search_client"] is fakes.search


@pytest.mark.parametrize("question", ["", "   ", "\n\t "])
def test_US_4_T_4_rejects_an_empty_question_without_calling_anything(
    fakes: Fakes, question: str
) -> None:
    response = ask(fakes, question=question)

    assert response.status_code == 400
    assert response.json() == {"detail": "Question is empty."}
    fakes.context.assert_not_called()
    fakes.generate_query.assert_not_called()
    fakes.generate_answer.assert_not_called()


def test_US_4_T_4_an_unavailable_model_at_the_query_step_is_a_502(fakes: Fakes) -> None:
    fakes.generate_query.side_effect = LLMUnavailableError("down")

    response = ask(fakes)

    assert response.status_code == 502
    assert response.json() == {"detail": "The language model is unavailable."}
    fakes.generate_answer.assert_not_called()


def test_US_4_T_4_an_unavailable_model_at_the_answer_step_is_a_502(fakes: Fakes) -> None:
    fakes.generate_answer.side_effect = LLMUnavailableError("down")

    response = ask(fakes)

    assert response.status_code == 502
    assert response.json() == {"detail": "The language model is unavailable."}


def test_US_4_T_4_an_unsupported_question_runs_no_search(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.ask import generate_answer as real_generate_answer

    fakes.generate_query.return_value = UNSUPPORTED_QUERY
    monkeypatch.setattr(ask_module, "generate_answer", real_generate_answer)

    response = ask(fakes)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unsupported"
    assert body["query"] is None
    assert body["answer"] == UNSUPPORTED_QUERY.explanation
    assert body["lines"] == []
    assert fakes.search.method_calls == [("close", (), {})]  # nothing but the close


def test_US_4_T_4_a_file_with_no_lines_is_no_match_without_the_model(
    fakes: Fakes,
) -> None:
    fakes.context.return_value = FileContext(lines_total=0)

    response = ask(fakes)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "no_match"
    assert body["answer"] == "I don't know."
    assert body["lines"] == []
    assert body["query"] is None
    assert body["usage"] == {"input_tokens": 0, "output_tokens": 0}
    fakes.generate_query.assert_not_called()
    fakes.generate_answer.assert_not_called()


@pytest.mark.parametrize("missing", ["file_id", "question"])
def test_US_4_T_4_a_missing_field_is_a_422(fakes: Fakes, missing: str) -> None:
    body = {"file_id": FILE_ID, "question": QUESTION}
    del body[missing]

    response = fakes.client.post("/api/ask", json=body)

    assert response.status_code == 422
    fakes.generate_query.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [SearchConnectionError("N/A", "down", Exception("down")), RuntimeError("incomplete")],
)
def test_US_4_T_4_a_search_failure_is_a_500_with_no_answer(
    fakes: Fakes, error: Exception
) -> None:
    fakes.generate_answer.side_effect = error

    response = ask(fakes)

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


def test_US_4_T_4_an_unsafe_query_is_a_500_not_a_400(fakes: Fakes) -> None:
    # UnsafeQueryError is a ValueError; it must not be mistaken for a bad request.
    fakes.generate_answer.side_effect = UnsafeQueryError("not scoped to this file")

    response = ask(fakes)

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


@pytest.mark.parametrize("failure", [None, "answer", "search"])
def test_US_4_T_4_the_search_client_is_closed_after_every_request(
    fakes: Fakes, failure: str | None
) -> None:
    if failure == "answer":
        fakes.generate_answer.side_effect = LLMUnavailableError("down")
    elif failure == "search":
        fakes.generate_answer.side_effect = RuntimeError("incomplete")

    ask(fakes)

    fakes.search.close.assert_called_once_with()
