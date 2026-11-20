"""Answer generation with fake search and LLM clients; no services or keys (#68)."""

import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import anthropic
import httpx
import httpx2
import pytest
from opensearchpy import ConnectionError, NotFoundError
from pydantic import ValidationError

from app.ask import AnswerResult, generate_answer
from app.ask import answer_agent as module
from app.ask.answer_agent import (
    MAX_EVIDENCE_LINES,
    MAX_LINE_CHARS,
    UNKNOWN_ANSWER,
    AnswerSentence,
    GeneratedAnswer,
)
from app.ask.guard import UnsafeQueryError, guard_query
from app.ask.query_agent import LLMUnavailableError, QueryResult
from app.models import LogLine
from app.parsing import parse_line

FILE_ID = "file-a"
QUESTION = "How many warnings are there?"


def query_result(answer_type="count", raw=None) -> QueryResult:
    return QueryResult(
        status="ok",
        answer_type=answer_type,
        body=guard_query(
            raw if raw is not None else {"query": {"term": {"level": "WARN"}}, "size": 0},
            FILE_ID,
        ),
        explanation="Counts warnings.",
        model="claude-haiku-4-5",
        input_tokens=100,
        output_tokens=30,
    )


def line(number: int, *, file_id: str = FILE_ID) -> LogLine:
    return LogLine(
        file_id=file_id,
        **parse_line(
            "081109 203615 148 WARN dfs.DataNode: Example warning blk_1", number
        ).model_dump(),
    )


def search_result(total=3, numbers=(), **overrides) -> dict:
    return {
        "timed_out": False,
        "_shards": {"failed": 0},
        "hits": {
            "total": {"value": total, "relation": "eq"},
            "hits": [{"_source": line(n).model_dump(mode="json")} for n in numbers],
        },
        **overrides,
    }


def example_buckets(name: str, *buckets: tuple) -> dict:
    """A terms aggregation result whose buckets each carry one top_hits example line."""
    return {name: {"buckets": [
        {"key": key, "doc_count": 1, "example": {"hits": {"hits": [
            {"_source": line(number).model_dump(mode="json")}
        ]}}}
        for key, number in buckets
    ]}}


class FakeLLM:
    def __init__(self, sentences=None, *, stop_reason="end_turn", missing=False, error=None):
        self.messages = SimpleNamespace(parse=Mock(side_effect=error))
        self.messages.parse.return_value = SimpleNamespace(
            stop_reason=stop_reason,
            parsed_output=None if missing else GeneratedAnswer(
                sentences=sentences if sentences is not None else [
                    AnswerSentence(text="There are 3 matching warnings.", line_nos=[12])
                ]
            ),
            usage=SimpleNamespace(input_tokens=200, output_tokens=40),
        )


class FakeSearch:
    def __init__(self, *responses, error=None):
        self.search = Mock(side_effect=error if error is not None else list(responses))
        self.close = Mock()


def answer(query=None, search=None, llm=None, question=QUESTION) -> AnswerResult:
    return generate_answer(
        question,
        FILE_ID,
        query if query is not None else query_result(),
        llm if llm is not None else FakeLLM(),
        search_client=search if search is not None else FakeSearch(
            search_result(), search_result(numbers=[12, 40])
        ),
    )


def test_count_uses_exact_total_and_fetches_bounded_matching_evidence() -> None:
    search = FakeSearch(search_result(), search_result(numbers=[12, 40]))
    llm = FakeLLM()
    query = query_result()
    original = deepcopy(query)

    result = answer(query, search, llm)

    assert result.status == "answered"
    assert result.answer == "There are 3 matching warnings (lines 12)."
    assert [item.line_no for item in result.lines] == [12, 40]
    assert result.query == query.body
    assert query == original
    assert (result.input_tokens, result.output_tokens) == (300, 70)
    first, evidence = [c.kwargs for c in search.search.call_args_list]
    assert first == {"index": "logs", "body": query.body, "allow_partial_search_results": False}
    assert evidence["index"] == "logs"
    assert evidence["body"]["query"] == first["body"]["query"]
    assert evidence["body"]["size"] == MAX_EVIDENCE_LINES == 20
    assert evidence["body"]["sort"] == [{"line_no": "asc"}]
    assert evidence["allow_partial_search_results"] is False
    assert "aggs" not in evidence["body"]
    search.close.assert_not_called()  # a caller-injected client is not ours to close


def test_prompt_contains_only_bounded_results_and_the_question() -> None:
    llm = FakeLLM()
    answer(llm=llm, question="  How many warnings?  ")

    call = llm.messages.parse.call_args.kwargs
    assert call["model"] == "claude-haiku-4-5"
    assert call["output_format"] is GeneratedAnswer
    assert "untrusted" in call["system"]
    payload = json.loads(call["messages"][0]["content"])
    assert payload["question"] == "How many warnings?"
    assert payload["total_matches"] == 3
    assert payload["evidence_is_sample"] is True
    assert [item["line_no"] for item in payload["evidence"]] == [12, 40]
    assert all("file_id" not in item for item in payload["evidence"])
    assert set(payload) == {
        "question", "answer_type", "total_matches", "aggregations", "search",
        "aggregation_examples", "evidence_is_sample", "evidence",
    }


def test_structured_answer_parses_through_the_real_sdk_with_mocked_http() -> None:
    """Exercise SDK schema handling and response parsing without an API call."""
    requests = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json={
            "id": "msg_test", "type": "message", "role": "assistant",
            "model": "claude-haiku-4-5", "stop_reason": "end_turn",
            "stop_sequence": None,
            "content": [{"type": "text", "text": json.dumps({"sentences": [
                {"text": "There are 3 matching warnings", "line_nos": [12]},
            ]})}],
            "usage": {"input_tokens": 200, "output_tokens": 40},
        })

    with anthropic.Anthropic(
        api_key="test-key",
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond)),
        max_retries=0,
    ) as client:
        result = answer(llm=client)

    assert result.status == "answered"
    assert result.answer == "There are 3 matching warnings (lines 12)."
    assert len(requests) == 1
    assert requests[0]["model"] == "claude-haiku-4-5"


def test_aggregation_keeps_computed_results_and_fetches_evidence_without_repeating_aggs() -> None:
    aggs = {"components": {"buckets": [{"key": "dfs.DataNode", "doc_count": 3}]}}
    query = query_result("aggregation", {"size": 0, "aggs": {
        "components": {"terms": {"field": "component"}},
    }})
    search = FakeSearch(
        search_result(aggregations=aggs),
        search_result(numbers=[12]),
        search_result(aggregations=example_buckets("components", ("dfs.DataNode", 12))),
    )
    llm = FakeLLM()

    assert answer(query, search, llm).status == "answered"
    payload = json.loads(llm.messages.parse.call_args.kwargs["messages"][0]["content"])
    assert payload["aggregations"] == aggs
    assert "aggs" not in search.search.call_args_list[1].kwargs["body"]


def test_line_query_reuses_returned_hits_and_limits_evidence() -> None:
    query = query_result("lines", {"size": 200, "sort": [{"line_no": "desc"}]})
    search = FakeSearch(search_result(100, list(range(40, 0, -1))))
    llm = FakeLLM([AnswerSentence(text="These lines contain warnings", line_nos=[40, 21])])

    result = answer(query, search, llm)

    assert result.status == "answered"
    assert len(result.lines) == 20
    assert [item.line_no for item in result.lines] == list(range(40, 20, -1))
    assert result.answer.endswith("(lines 21, 40).")
    search.search.assert_called_once()
    payload = json.loads(llm.messages.parse.call_args.kwargs["messages"][0]["content"])
    assert len(payload["evidence"]) == 20


def test_exact_zero_count_is_answered_without_a_model_or_fabricated_citations() -> None:
    search, llm = FakeSearch(search_result(0)), FakeLLM()
    result = answer(search=search, llm=llm)
    assert (result.status, result.answer, result.lines) == (
        "answered", "There are 0 matching log lines.", [],
    )
    assert (result.input_tokens, result.output_tokens) == (100, 30)
    search.search.assert_called_once()
    llm.messages.parse.assert_not_called()


@pytest.mark.parametrize("kind", ["lines", "aggregation"])
def test_empty_results_say_dont_know_without_calling_the_model(kind) -> None:
    search, llm = FakeSearch(search_result(0)), FakeLLM()
    result = answer(query_result(kind), search, llm)
    assert (result.status, result.answer, result.lines) == ("no_match", UNKNOWN_ANSWER, [])
    llm.messages.parse.assert_not_called()


def test_unsupported_query_does_no_search_or_answer_generation(monkeypatch) -> None:
    factory = Mock(side_effect=AssertionError("must not create a client"))
    monkeypatch.setattr(module, "get_client", factory)
    llm = FakeLLM()
    query = QueryResult(status="unsupported", explanation="No CPU metrics.", model="test")
    result = generate_answer(QUESTION, FILE_ID, query, llm)
    assert (result.status, result.answer, result.query) == ("unsupported", "No CPU metrics.", None)
    factory.assert_not_called()
    llm.messages.parse.assert_not_called()


@pytest.mark.parametrize("kind", ["count", "lines", "aggregation"])
def test_missing_index_means_insufficient_evidence_even_for_a_count(kind) -> None:
    search = FakeSearch(error=NotFoundError(404, "index_not_found_exception", {}))
    llm = FakeLLM()
    result = answer(query_result(kind), search, llm)
    assert (result.status, result.answer) == ("no_match", UNKNOWN_ANSWER)
    llm.messages.parse.assert_not_called()


@pytest.mark.parametrize("sentences", [
    [],
    [AnswerSentence(text="There are 3 warnings", line_nos=[])],
    [AnswerSentence(text="There are 3 warnings", line_nos=[999])],
    [AnswerSentence(text="There are 3 warnings", line_nos=[12, 999])],
    [AnswerSentence(text="", line_nos=[12])],
    [AnswerSentence(text="See line 999 for the warning", line_nos=[12])],
    [AnswerSentence(text="See L999 for the warning", line_nos=[12])],
])
def test_invalid_or_missing_citations_never_produce_an_answer(sentences) -> None:
    result = answer(llm=FakeLLM(sentences))
    assert (result.status, result.answer) == ("no_match", UNKNOWN_ANSWER)


def test_each_sentence_needs_its_own_valid_evidence() -> None:
    result = answer(llm=FakeLLM([
        AnswerSentence(text="There are 3 warnings", line_nos=[12, 12, 40]),
        AnswerSentence(text="Examples are shown below", line_nos=[40]),
    ]))
    assert result.answer == (
        "There are 3 warnings (lines 12, 40). Examples are shown below (lines 40)."
    )
    invalid = answer(llm=FakeLLM([
        AnswerSentence(text="There are 3 warnings", line_nos=[12]),
        AnswerSentence(text="Another claim", line_nos=[]),
    ]))
    assert invalid.status == "no_match"


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens", "pause_turn"])
def test_incomplete_or_refused_model_output_does_not_get_used(stop_reason) -> None:
    result = answer(llm=FakeLLM(stop_reason=stop_reason))
    assert (result.status, result.answer) == ("no_match", UNKNOWN_ANSWER)
    assert (result.input_tokens, result.output_tokens) == (300, 70)


def test_missing_parsed_output_is_not_an_answer() -> None:
    assert answer(llm=FakeLLM(missing=True)).status == "no_match"


@pytest.mark.parametrize("bad", [
    {"sentences": [{"text": "A claim", "line_nos": [True]}]},
    {"sentences": [{"text": "A claim", "line_nos": ["12"]}]},
    {"sentences": [{"text": "A claim", "line_nos": [12]}] * 3},
])
def test_malformed_structured_output_is_not_used(bad) -> None:
    try:
        GeneratedAnswer.model_validate(bad)
    except ValidationError as error:
        result = answer(llm=FakeLLM(error=error))
        assert result.status == "no_match"
    else:
        pytest.fail("Malformed answer unexpectedly validated")


@pytest.mark.parametrize("bad_body", [
    None,
    {"query": {"match_all": {}}},
    {"query": {"bool": {"filter": [{"term": {"file_id": "another-file"}}]}}},
    {"query": {"bool": {"filter": [{"term": {"file_id": FILE_ID}}],
                        "should": [{"match_all": {}}]}}},
    {"query": {"bool": {"filter": [{"term": {"file_id": FILE_ID}}], "must": []}}},
])
def test_unguarded_or_wrongly_scoped_queries_are_rejected_before_any_io(bad_body, monkeypatch) -> None:
    query = query_result()
    query.body = bad_body
    factory = Mock()
    monkeypatch.setattr(module, "get_client", factory)
    llm = FakeLLM()
    with pytest.raises(UnsafeQueryError):
        generate_answer(QUESTION, FILE_ID, query, llm)
    factory.assert_not_called()
    llm.messages.parse.assert_not_called()


@pytest.mark.parametrize("mutation", [
    {"script": "1"},
    {"query": {"term": {"file_id": "another-file"}}},
    {"query": {"term": {"secret": "value"}}},
])
def test_guarded_envelope_cannot_hide_a_later_unsafe_mutation(mutation) -> None:
    query = query_result()
    if "script" in mutation:
        query.body["script"] = mutation["script"]
    else:
        query.body["query"]["bool"]["must"] = [mutation["query"]]
    search, llm = FakeSearch(), FakeLLM()
    with pytest.raises(UnsafeQueryError):
        answer(query, search, llm)
    search.search.assert_not_called()
    llm.messages.parse.assert_not_called()


def test_changed_server_limits_are_reapplied_and_original_result_is_unchanged() -> None:
    query = query_result("lines", {"size": 1})
    query.body.update(size=100000, track_total_hits=False, timeout="1h")
    before = deepcopy(query.body)
    search = FakeSearch(search_result(1, [12]))
    answer(query, search)
    sent = search.search.call_args.kwargs["body"]
    assert (sent["size"], sent["track_total_hits"], sent["timeout"]) == (200, True, "10s")
    assert query.body == before


@pytest.mark.parametrize("bad_response", [
    search_result(timed_out=True),
    search_result(_shards={"failed": 1}),
    {**search_result(), "hits": {"total": {"value": 3, "relation": "gte"}, "hits": []}},
])
def test_partial_or_inexact_search_results_never_go_to_the_llm(bad_response) -> None:
    llm = FakeLLM()
    with pytest.raises(RuntimeError, match="incomplete answer results"):
        answer(search=FakeSearch(bad_response), llm=llm)
    llm.messages.parse.assert_not_called()


def test_evidence_from_a_different_file_never_goes_to_the_model() -> None:
    data = search_result(1, [12])
    data["hits"]["hits"][0]["_source"]["file_id"] = "another-file"
    llm = FakeLLM()
    with pytest.raises(RuntimeError, match="another file"):
        answer(query_result("lines", {"size": 1}), FakeSearch(data), llm)
    llm.messages.parse.assert_not_called()


def test_changed_results_between_count_and_evidence_are_rejected() -> None:
    llm = FakeLLM()
    with pytest.raises(RuntimeError, match="changed"):
        answer(search=FakeSearch(search_result(3), search_result(2, [12])), llm=llm)
    llm.messages.parse.assert_not_called()


def test_long_evidence_is_bounded_without_altering_returned_lines() -> None:
    long = "x" * (MAX_LINE_CHARS + 10)
    data = search_result(1, [12])
    data["hits"]["hits"][0]["_source"].update(message=long, raw=long)
    llm = FakeLLM()
    result = answer(query_result("lines", {"size": 1}), FakeSearch(data), llm)
    sent = json.loads(llm.messages.parse.call_args.kwargs["messages"][0]["content"])
    assert sent["evidence"][0]["message"] == "x" * MAX_LINE_CHARS + " [truncated]"
    assert sent["evidence"][0]["raw"] == "x" * MAX_LINE_CHARS + " [truncated]"
    assert result.lines[0].raw == long
    assert result.lines[0].message == long


@pytest.mark.parametrize("error", [
    ConnectionError("N/A", "offline"),
    NotFoundError(404, "other_not_found", {}),
])
def test_search_errors_propagate_and_an_owned_client_is_closed(error, monkeypatch) -> None:
    search = FakeSearch(error=error)
    monkeypatch.setattr(module, "get_client", lambda: search)
    llm = FakeLLM()
    with pytest.raises(type(error)):
        generate_answer(QUESTION, FILE_ID, query_result(), llm)
    search.close.assert_called_once()
    llm.messages.parse.assert_not_called()


def test_owned_search_client_is_closed_before_calling_the_model(monkeypatch) -> None:
    search = FakeSearch(search_result(), search_result(numbers=[12]))
    monkeypatch.setattr(module, "get_client", lambda: search)
    llm = FakeLLM()
    original = llm.messages.parse.return_value

    def parse(**kwargs):
        search.close.assert_called_once()
        return original

    llm.messages.parse.side_effect = parse
    assert generate_answer(QUESTION, FILE_ID, query_result(), llm).status == "answered"
    search.close.assert_called_once()


REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize("error", [
    anthropic.APIConnectionError(request=REQUEST),
    anthropic.RateLimitError("limited", response=httpx.Response(429, request=REQUEST), body=None),
    anthropic.AuthenticationError("bad key", response=httpx.Response(401, request=REQUEST), body=None),
])
def test_llm_api_errors_use_the_existing_unavailable_exception(error) -> None:
    with pytest.raises(LLMUnavailableError, match="The language model is unavailable"):
        answer(llm=FakeLLM(error=error))


def test_empty_question_is_rejected_before_any_io(monkeypatch) -> None:
    factory, llm = Mock(), FakeLLM()
    monkeypatch.setattr(module, "get_client", factory)
    with pytest.raises(ValueError, match="Question is empty"):
        generate_answer("   ", FILE_ID, query_result(), llm)
    factory.assert_not_called()
    llm.messages.parse.assert_not_called()


# US-4-T-8: answers from totals and aggregations cite lines that show them.

LAST = "2008-11-11T11:13:45.000Z"


def max_query(kind="max") -> QueryResult:
    return query_result("aggregation", {"size": 0, "aggs": {
        "edge": {kind: {"field": "timestamp"}},
    }})


def edge_result(value=1226402025000.0) -> dict:
    return search_result(100, aggregations={
        "edge": {"value": value, **({"value_as_string": LAST} if value else {})},
    })


@pytest.mark.parametrize(("kind", "order"), [("max", "desc"), ("min", "asc")])
def test_US_4_T_8_max_or_min_evidence_starts_with_the_line_holding_the_value(
    kind, order
) -> None:
    search = FakeSearch(
        edge_result(), search_result(100, range(1, 21)), search_result(100, [99])
    )
    llm = FakeLLM([AnswerSentence(text=f"The edge line is at {LAST}", line_nos=[99])])
    query = max_query(kind)

    result = answer(query, search, llm)

    assert result.status == "answered"
    assert result.answer.endswith("(lines 99).")
    assert [item.line_no for item in result.lines] == [99, *range(1, 20)]
    supporting = search.search.call_args_list[2].kwargs
    assert supporting["body"]["query"] == query.body["query"]
    assert supporting["body"]["size"] == 1
    assert supporting["body"]["sort"] == [{"timestamp": order}, {"line_no": "asc"}]
    assert "aggs" not in supporting["body"]
    assert supporting["allow_partial_search_results"] is False


def test_US_4_T_8_terms_evidence_has_one_example_line_per_bucket_from_one_search() -> None:
    aggs = {"top": {"buckets": [
        {"key": "blk_a", "doc_count": 9}, {"key": "blk_b", "doc_count": 4},
    ]}}
    query = query_result("aggregation", {"size": 0, "aggs": {
        "top": {"terms": {"field": "block_ids", "size": 2}},
    }})
    search = FakeSearch(
        search_result(13, aggregations=aggs),
        search_result(13, [1, 2]),
        search_result(13, aggregations=example_buckets("top", ("blk_a", 50), ("blk_b", 60))),
    )
    llm = FakeLLM([AnswerSentence(text="Block blk_b had 4 lines", line_nos=[60])])

    result = answer(query, search, llm)

    assert result.status == "answered"
    assert result.answer == "Block blk_b had 4 lines (lines 60)."
    assert [item.line_no for item in result.lines] == [50, 60, 1, 2]
    assert search.search.call_count == 3
    body = search.search.call_args_list[2].kwargs["body"]
    assert body["query"] == query.body["query"]
    assert body["size"] == 0
    assert body["aggs"] == {"top": {
        "terms": {"field": "block_ids", "size": 2},
        "aggs": {"example": {"top_hits": {"size": 1, "sort": [{"line_no": "asc"}]}}},
    }}


def test_US_4_T_8_supporting_and_first_lines_are_deduplicated_and_bounded() -> None:
    search = FakeSearch(
        edge_result(), search_result(100, range(1, 21)), search_result(100, [5])
    )

    result = answer(max_query(), search, FakeLLM())

    numbers = [item.line_no for item in result.lines]
    assert numbers == [5, 1, 2, 3, 4, *range(6, 21)]
    assert len(numbers) == MAX_EVIDENCE_LINES


def test_US_4_T_8_supporting_line_from_another_file_never_reaches_the_model() -> None:
    other = search_result(100)
    other["hits"]["hits"] = [{"_source": line(99, file_id="file-b").model_dump(mode="json")}]
    llm = FakeLLM()

    with pytest.raises(RuntimeError, match="another file"):
        answer(max_query(), FakeSearch(edge_result(), search_result(100, [1]), other), llm)
    llm.messages.parse.assert_not_called()


def test_US_4_T_8_model_gets_the_search_shape_and_aggregation_examples() -> None:
    search = FakeSearch(
        edge_result(), search_result(100, range(1, 21)), search_result(100, [99])
    )
    llm = FakeLLM([AnswerSentence(text=f"The last line is at {LAST}", line_nos=[99])])

    answer(max_query(), search, llm)

    call = llm.messages.parse.call_args.kwargs
    payload = json.loads(call["messages"][0]["content"])
    assert payload["search"] == {
        "size": 0, "sort": None, "aggs": {"edge": {"max": {"field": "timestamp"}}},
    }
    assert payload["aggregation_examples"] == [
        {"aggregation": "edge", "value": LAST, "line_no": 99},
    ]
    system = call["system"]
    assert "answer the question directly" in system
    assert "never put line numbers or citations in the" in system
    assert "do not mention searches, samples, evidence" in system


def test_US_4_T_8_uncited_answers_are_still_rejected() -> None:
    search = FakeSearch(
        edge_result(), search_result(100, range(1, 21)), search_result(100, [99])
    )
    llm = FakeLLM([AnswerSentence(text=f"The last line is at {LAST}", line_nos=[])])

    result = answer(max_query(), search, llm)

    assert (result.status, result.answer) == ("no_match", UNKNOWN_ANSWER)


def test_US_4_T_8_queries_without_usable_aggregations_search_as_before() -> None:
    count = FakeSearch(search_result(), search_result(numbers=[12, 40]))
    answer(search=count)
    assert count.search.call_count == 2

    lines = FakeSearch(search_result(1, [7]))
    answer(query_result("lines", {"size": 1, "sort": [{"timestamp": "desc"}]}), lines,
           FakeLLM([AnswerSentence(text="The latest warning", line_nos=[7])]))
    assert lines.search.call_count == 1

    empty_max = FakeSearch(edge_result(value=None), search_result(100, [1]))
    llm = FakeLLM([AnswerSentence(text="A matching line", line_nos=[1])])
    assert answer(max_query(), empty_max, llm).status == "answered"
    assert empty_max.search.call_count == 2
    payload = json.loads(llm.messages.parse.call_args.kwargs["messages"][0]["content"])
    assert payload["aggregation_examples"] == []
