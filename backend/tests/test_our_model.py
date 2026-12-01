"""US-10-T-3: answer with our fine-tuned query model through POST /api/ask.

The real pipeline runs with fakes for every outside service: our model's
server, the API model, the file context and OpenSearch. CI needs no GPU, model,
server, API key or OpenSearch.
"""

import json
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api import ask as ask_module
from app.api.ask import get_context_reader
from app.ask import (
    FileContext,
    LLMUnavailableError,
    get_llm_client,
    get_our_model_client,
)
from app.ask.answer_agent import AnswerSentence, GeneratedAnswer
from app.ask.our_model import OurModelClient, parse_reply
from app.ask.prompt import SYSTEM_PROMPT, user_message
from app.main import app

FILE_ID = "file-a"
QUESTION = "Which lines report a verification failure?"
CONTEXT = FileContext(lines_total=1)
OUR_NAME = "query-lora-qwen25-coder-1p5b-v1"
COMPLETE = {"timed_out": False, "_shards": {"failed": 0}}
GOOD_REPLY = json.dumps(
    {
        "status": "ok",
        "answer_type": "lines",
        "query_json": json.dumps({"query": {"match": {"message": "verification"}}, "size": 20}),
        "explanation": "Lines whose message mentions verification.",
    }
)


class FakeOurModel:
    """Stands in for OurModelClient: canned reply, recorded messages."""

    def __init__(self, reply: str = GOOD_REPLY, *, tokens: tuple[int, int] = (100, 20),
                 error: Exception | None = None) -> None:
        self.model = OUR_NAME
        self.reply = reply
        self.tokens = tokens
        self.error = error
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages: list[dict[str, str]]) -> tuple[str, int, int]:
        self.calls.append(messages)
        if self.error is not None:
            raise self.error
        return self.reply, *self.tokens


def model_response(parsed_output: Any, *, input_tokens: int, output_tokens: int):
    return SimpleNamespace(
        stop_reason="end_turn",
        parsed_output=parsed_output,
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
    )


def answer_response() -> SimpleNamespace:
    return model_response(
        GeneratedAnswer(sentences=[AnswerSentence(text="Block blk_-42 failed verification", line_nos=[3])]),
        input_tokens=5,
        output_tokens=3,
    )


def api_query_response() -> SimpleNamespace:
    from app.ask.query_agent import GeneratedQuery

    return model_response(
        GeneratedQuery(
            status="ok",
            answer_type="lines",
            query_json='{"query":{"term":{"level":"ERROR"}},"size":20}',
            explanation="ERROR lines.",
        ),
        input_tokens=11,
        output_tokens=7,
    )


class FakeLLM:
    def __init__(self, *responses: SimpleNamespace) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        return self.responses.pop(0)


class FakeSearch:
    def __init__(self, *responses: dict[str, Any]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def search(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return self.responses.pop(0)

    def close(self) -> None:
        pass


def one_hit() -> dict[str, Any]:
    source = {
        "file_id": FILE_ID,
        "line_no": 3,
        "timestamp": "2008-11-09T20:36:15",
        "pid": 148,
        "level": "ERROR",
        "component": "dfs.DataNode",
        "message": "Verification failed for blk_-42",
        "raw": "081109 203615 148 ERROR dfs.DataNode: Verification failed for blk_-42",
        "parsed": True,
        "block_ids": ["blk_-42"],
        "event_id": None,
    }
    return {**COMPLETE, "hits": {"total": {"value": 1, "relation": "eq"}, "hits": [{"_source": source}]}}


@dataclass
class Harness:
    client: TestClient
    ours: FakeOurModel
    llm: FakeLLM
    search: FakeSearch

    def ask(self, **extra: Any):
        return self.client.post("/api/ask", json={"file_id": FILE_ID, "question": QUESTION, **extra})


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch):
    made: list[Harness] = []

    def start(ours: FakeOurModel, llm: FakeLLM, search: FakeSearch) -> Harness:
        app.dependency_overrides[get_our_model_client] = lambda: ours
        app.dependency_overrides[get_llm_client] = lambda: llm
        app.dependency_overrides[get_context_reader] = lambda: (lambda _file_id: CONTEXT)
        monkeypatch.setattr(ask_module, "get_client", lambda: search)
        made.append(Harness(TestClient(app), ours, llm, search))
        return made[-1]

    yield start
    for item in made:
        item.client.close()
    for dependency in (get_our_model_client, get_llm_client, get_context_reader):
        app.dependency_overrides.pop(dependency, None)


def test_US_10_T_3_ours_writes_the_query_from_the_trained_messages_and_answers(harness) -> None:
    h = harness(FakeOurModel("Here is the query:\n```json\n" + GOOD_REPLY + "\n```"),
                FakeLLM(answer_response()), FakeSearch(one_hit()))

    response = h.ask(model="ours")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["model"] == OUR_NAME
    assert [line["line_no"] for line in body["lines"]] == [3]
    assert h.ours.calls == [[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message(QUESTION, CONTEXT)},
    ]]
    # The guarded query is what ran: our model's match, scoped to this file.
    assert h.search.calls[0]["body"]["query"]["bool"]["must"] == [{"match": {"message": "verification"}}]
    assert h.search.calls[0]["body"]["query"]["bool"]["filter"] == [{"term": {"file_id": FILE_ID}}]


@pytest.mark.parametrize("extra", [{}, {"model": "api"}])
def test_US_10_T_3_api_or_no_model_uses_the_api_model_and_never_ours(harness, extra) -> None:
    h = harness(FakeOurModel(), FakeLLM(api_query_response(), answer_response()), FakeSearch(one_hit()))

    response = h.ask(**extra)

    assert response.status_code == 200
    assert response.json()["status"] == "answered"
    assert h.ours.calls == []
    assert len(h.llm.calls) == 2


def test_US_10_T_3_unknown_model_is_a_400_and_calls_no_model(harness) -> None:
    h = harness(FakeOurModel(), FakeLLM(), FakeSearch())

    response = h.ask(model="gpt")

    assert response.status_code == 400
    assert response.json() == {"detail": "model must be api or ours."}
    assert h.ours.calls == [] and h.llm.calls == [] and h.search.calls == []


def test_US_10_T_3_answer_step_uses_the_api_model_from_llm_model(harness, monkeypatch) -> None:
    monkeypatch.setenv("LLM_MODEL", "claude-test-model")
    h = harness(FakeOurModel(), FakeLLM(answer_response()), FakeSearch(one_hit()))

    response = h.ask(model="ours")

    assert response.status_code == 200
    assert [call["model"] for call in h.llm.calls] == ["claude-test-model"]
    assert response.json()["model"] == OUR_NAME


def test_US_10_T_3_unreachable_model_is_a_502_without_falling_back(harness) -> None:
    h = harness(FakeOurModel(error=LLMUnavailableError("down")), FakeLLM(), FakeSearch())

    response = h.ask(model="ours")

    assert response.status_code == 502
    assert response.json() == {"detail": "The language model is unavailable."}
    assert h.llm.calls == [] and h.search.calls == []


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        ("I can't write that query.", "Our model's reply wasn't a query."),
        (json.dumps({"status": "ok", "answer_type": "lines",
                     "query_json": '{"query":{"script":{"script":"1"}}}', "explanation": ""}),
         "Scripts are not allowed"),
        (json.dumps({"status": "ok", "answer_type": "lines",
                     "query_json": '{"query":{"term":{"file_id":"someone-else"}},"size":20}',
                     "explanation": ""}),
         "must not use file_id"),
    ],
)
def test_US_10_T_3_bad_or_unsafe_replies_are_unsupported_and_nothing_runs(harness, reply, reason) -> None:
    h = harness(FakeOurModel(reply), FakeLLM(), FakeSearch())

    response = h.ask(model="ours")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "unsupported"
    assert reason in body["answer"]
    assert body["query"] is None
    assert h.search.calls == [] and h.llm.calls == []


def test_US_10_T_3_usage_adds_our_tokens_to_the_answer_step(harness) -> None:
    h = harness(FakeOurModel(tokens=(1200, 80)), FakeLLM(answer_response()), FakeSearch(one_hit()))

    response = h.ask(model="ours")

    assert response.json()["usage"] == {"input_tokens": 1205, "output_tokens": 83}


def test_US_10_T_3_parse_reply_reads_the_object_inside_surrounding_text() -> None:
    assert parse_reply("```json\n" + GOOD_REPLY + "\n```").status == "ok"
    assert parse_reply("no braces here") is None
    assert parse_reply('{"status": "ok"}') is None


# --- OurModelClient against a real local HTTP server ---------------------------


class _Server:
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.requests: list[tuple[str, dict[str, Any]]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802 - http.server's name
                length = int(self.headers["Content-Length"])
                outer.requests.append((self.path, json.loads(self.rfile.read(length))))
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: Any) -> None:
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def test_US_10_T_3_client_sends_an_openai_chat_request_to_query_model_url(monkeypatch) -> None:
    server = _Server(200, {"choices": [{"message": {"content": GOOD_REPLY}}],
                           "usage": {"prompt_tokens": 1300, "completion_tokens": 60}})
    try:
        monkeypatch.setenv("QUERY_MODEL_URL", server.url + "/")
        client = OurModelClient()
        text, prompt_tokens, completion_tokens = client.complete([{"role": "user", "content": "hi"}])
    finally:
        server.close()

    assert (text, prompt_tokens, completion_tokens) == (GOOD_REPLY, 1300, 60)
    path, sent = server.requests[0]
    assert path == "/v1/chat/completions"
    assert sent["model"] == OUR_NAME
    assert sent["messages"] == [{"role": "user", "content": "hi"}]
    assert sent["temperature"] == 0


def test_US_10_T_3_client_raises_unavailable_for_http_errors_and_no_server() -> None:
    server = _Server(500, {"error": "boom"})
    try:
        with pytest.raises(LLMUnavailableError):
            OurModelClient(base_url=server.url).complete([])
    finally:
        server.close()
    with pytest.raises(LLMUnavailableError):
        OurModelClient(base_url=server.url, timeout=2).complete([])  # nothing listens now


def test_US_10_T_3_client_counts_missing_usage_as_zero() -> None:
    server = _Server(200, {"choices": [{"message": {"content": "{}"}}]})
    try:
        assert OurModelClient(base_url=server.url).complete([]) == ("{}", 0, 0)
    finally:
        server.close()
