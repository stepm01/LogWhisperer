"""Tests for the LLM query spike. No API calls and no OpenSearch needed."""

import json
from types import SimpleNamespace

import pytest

from ask import MAX_SIZE, GeneratedQuery, ask, guarded_body, read_answer
from run_eval import grade


class FakeClient:
    """Stands in for anthropic.Anthropic(): returns one canned response."""

    def __init__(self, generated, stop_reason="end_turn"):
        self.calls = []
        response = SimpleNamespace(
            parsed_output=generated,
            stop_reason=stop_reason,
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
        )
        self.messages = SimpleNamespace(parse=lambda **kwargs: self.calls.append(kwargs) or response)


def count_query(query: dict) -> GeneratedQuery:
    return GeneratedQuery(answer_type="count", query_json=json.dumps({"query": query}), explanation="")


def test_ask_sends_question_with_context_and_prices_tokens() -> None:
    client = FakeClient(count_query({"term": {"level": "WARN"}}))
    attempt = ask(client, "claude-haiku-4-5", "How many warnings?", "The file has 10 lines.")

    sent = client.calls[0]
    assert sent["model"] == "claude-haiku-4-5"
    assert sent["output_format"] is GeneratedQuery
    assert "The file has 10 lines." in sent["messages"][0]["content"]
    assert attempt.cost_usd == pytest.approx((1000 * 1.00 + 200 * 5.00) / 1_000_000)
    assert attempt.generated is not None and attempt.error is None


def test_ask_records_a_refusal_as_an_error() -> None:
    attempt = ask(FakeClient(None, stop_reason="refusal"), "claude-haiku-5-5", "q", "c")
    assert attempt.generated is None
    assert attempt.error == "model refused"


def test_guarded_body_scopes_to_file_and_caps_size() -> None:
    body = guarded_body(json.dumps({"query": {"match": {"message": "x"}}, "size": 50_000}), "f1")
    assert body["query"] == {
        "bool": {"filter": [{"term": {"file_id": "f1"}}], "must": [{"match": {"message": "x"}}]}
    }
    assert body["size"] == MAX_SIZE
    assert body["track_total_hits"] is True


def test_guarded_body_without_a_query_still_scopes_to_file() -> None:
    body = guarded_body(json.dumps({"aggs": {"c": {"terms": {"field": "component"}}}}), "f1")
    assert body["query"] == {"bool": {"filter": [{"term": {"file_id": "f1"}}]}}


@pytest.mark.parametrize("query_json", ['["not", "an object"]', '{"script": {}}', "not json"])
def test_guarded_body_rejects_bad_queries(query_json: str) -> None:
    with pytest.raises(ValueError):
        guarded_body(query_json, "f1")


def test_read_answer_for_each_type() -> None:
    response = {
        "hits": {"total": {"value": 3}, "hits": [{"_id": "f1:7"}, {"_id": "f1:2"}]},
        "aggregations": {"top": {"buckets": [{"key": "dfs.DataNode", "doc_count": 9}]}},
    }
    assert read_answer("count", response) == 3
    assert read_answer("lines", response) == [2, 7]
    assert read_answer("top_value", response) == "dfs.DataNode"


def test_grade_marks_wrong_and_invalid_queries() -> None:
    attempt = ask(FakeClient(count_query({"term": {"level": "WARN"}})), "claude-haiku-4-5", "q", "c")
    right = grade(attempt, 3, lambda body: {"hits": {"total": {"value": 3}, "hits": []}})
    wrong = grade(attempt, 4, lambda body: {"hits": {"total": {"value": 3}, "hits": []}})
    assert right["correct"] and not wrong["correct"]
    assert wrong["why"] == "expected 4, got 3"

    def broken_search(body):
        raise RuntimeError("search_phase_execution_exception")

    failed = grade(attempt, 3, broken_search)
    assert not failed["correct"] and "search_phase_execution_exception" in failed["why"]
