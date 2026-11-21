"""US-7-T-2: cached root-cause summary endpoint with fake external services."""

from collections.abc import Iterator
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError as SearchConnectionError
from opensearchpy import NotFoundError

from app.api import summaries as summary_api
from app.ask.query_agent import get_llm_client
from app.ask.summary import (
    GeneratedSummary,
    SummaryResult,
    SummarySentence,
)
from app.main import app

FILE_ID = "file-a"
BLOCK_ID = "blk_-42"
MODEL = "claude-haiku-5-5"
LINE_SOURCE = {
    "file_id": FILE_ID,
    "line_no": 12,
    "timestamp": "2008-11-09T20:36:15",
    "pid": 148,
    "level": "WARN",
    "component": "dfs.DataNode",
    "message": "Verification failed for blk_-42",
    "raw": "081109 203615 148 WARN dfs.DataNode: Verification failed for blk_-42",
    "parsed": True,
    "block_ids": [BLOCK_ID],
    "event_id": None,
}


class FakeLLM:
    def __init__(self, parsed: GeneratedSummary | None = None, error=None) -> None:
        self.parsed = parsed
        self.error = error
        self.calls: list[dict[str, Any]] = []
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=self.parsed,
            usage=SimpleNamespace(input_tokens=900, output_tokens=120),
        )


class FakeSearch:
    def __init__(self, lines: list[dict] | None = None, error=None) -> None:
        self.lines = [LINE_SOURCE] if lines is None else lines
        self.error = error
        self.search_calls: list[dict[str, Any]] = []
        self.close_calls = 0

    def search(self, **kwargs: Any) -> dict[str, Any]:
        self.search_calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return {"hits": {"hits": [{"_source": line} for line in self.lines]}}

    def close(self) -> None:
        self.close_calls += 1


@dataclass
class Harness:
    client: TestClient
    llm: FakeLLM
    search: FakeSearch
    read_cache: Mock
    write_cache: Mock


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator:
    harnesses: list[Harness] = []

    def start(
        llm: FakeLLM,
        search: FakeSearch,
        *,
        cached: list[SummaryResult | None] | None = None,
        read_error: Exception | None = None,
        write_error: Exception | None = None,
    ) -> Harness:
        read_cache = Mock(
            side_effect=read_error if read_error is not None else (cached or [None])
        )
        write_cache = Mock(side_effect=write_error)
        monkeypatch.setattr(summary_api, "read_summary", read_cache)
        monkeypatch.setattr(summary_api, "store_summary", write_cache)
        monkeypatch.setattr(summary_api, "get_client", lambda: search)
        app.dependency_overrides[get_llm_client] = lambda: llm
        client = TestClient(app)
        harness = Harness(client, llm, search, read_cache, write_cache)
        harnesses.append(harness)
        return harness

    yield start

    for harness in harnesses:
        harness.client.close()
    app.dependency_overrides.pop(get_llm_client, None)


def get(harness: Harness, block_id: str = BLOCK_ID, *, with_file: bool = True):
    params = {"file_id": FILE_ID} if with_file else None
    return harness.client.get(f"/api/anomalies/{block_id}/summary", params=params)


def summarized() -> tuple[GeneratedSummary, SummaryResult]:
    sentence = SummarySentence(text="The block failed verification.", line_nos=[12])
    return (
        GeneratedSummary(status="summarized", sentences=[sentence]),
        SummaryResult(
            status="summarized",
            sentences=[sentence],
            model=MODEL,
            input_tokens=900,
            output_tokens=120,
        ),
    )


def test_US_7_T_2_cache_miss_returns_and_stores_a_checked_cited_summary(api) -> None:
    generated, checked = summarized()
    harness = api(
        FakeLLM(generated),
        FakeSearch(),
        cached=[None, checked],
    )

    first = get(harness)
    second = get(harness)

    assert first.status_code == second.status_code == 200
    assert first.json() | {"took_ms": 0} == {
        "status": "summarized",
        "sentences": [
            {"text": "The block failed verification.", "line_nos": [12]}
        ],
        "model": MODEL,
        "took_ms": 0,
    }
    assert isinstance(first.json()["took_ms"], int)
    assert first.json()["took_ms"] >= 0
    assert second.json()["sentences"] == first.json()["sentences"]
    assert len(harness.llm.calls) == 1
    assert len(harness.search.search_calls) == 1
    query = harness.search.search_calls[0]["body"]
    assert query["query"]["bool"]["filter"] == [
        {"term": {"file_id": FILE_ID}},
        {"term": {"block_ids": BLOCK_ID}},
    ]
    harness.write_cache.assert_called_once_with(
        harness.search, FILE_ID, BLOCK_ID, checked
    )
    assert harness.read_cache.call_args_list[0].args == (
        harness.search,
        FILE_ID,
        BLOCK_ID,
        MODEL,
    )
    assert harness.search.close_calls == 2


def test_US_7_T_2_insufficient_evidence_is_cached_and_reused(api) -> None:
    checked = SummaryResult(status="insufficient_evidence", model=MODEL)
    llm = FakeLLM(
        GeneratedSummary(status="insufficient_evidence", sentences=[])
    )
    harness = api(llm, FakeSearch(), cached=[None, checked])

    first = get(harness)
    second = get(harness)

    assert first.status_code == second.status_code == 200
    assert first.json()["status"] == "insufficient_evidence"
    assert first.json()["sentences"] == second.json()["sentences"] == []
    assert len(llm.calls) == 1
    harness.write_cache.assert_called_once()
    assert harness.search.close_calls == 2


@pytest.mark.parametrize("missing_index", [False, True])
def test_US_7_T_2_unknown_block_or_logs_index_is_a_404_without_model_or_write(
    api, missing_index: bool
) -> None:
    error = (
        NotFoundError(404, "index_not_found_exception", {})
        if missing_index
        else None
    )
    harness = api(FakeLLM(), FakeSearch(lines=[], error=error))

    response = get(harness)

    assert response.status_code == 404
    assert response.json() == {"detail": "Block not found in this file."}
    assert harness.llm.calls == []
    harness.write_cache.assert_not_called()
    assert harness.search.close_calls == 1


def test_US_7_T_2_bad_block_is_400_and_missing_file_is_422_before_io(api) -> None:
    harness = api(FakeLLM(), FakeSearch(), cached=[None, None])

    malformed = get(harness, "block-42")
    missing_file = get(harness, with_file=False)

    assert malformed.status_code == 400
    assert malformed.json() == {
        "detail": "block_id must be an HDFS block or BGL node ID."
    }
    assert missing_file.status_code == 422
    harness.read_cache.assert_not_called()
    assert harness.search.search_calls == []
    assert harness.llm.calls == []
    assert harness.search.close_calls == 2


def test_US_8_T_1_AC5_summary_accepts_bgl_node_id(api) -> None:
    block_id = "bgl_node_R02-M1-N0-C:J12-U11"
    cached = SummaryResult(status="insufficient_evidence", model=MODEL)
    harness = api(FakeLLM(), FakeSearch(), cached=[cached])

    response = get(harness, block_id)

    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_evidence"
    harness.read_cache.assert_called_once_with(
        harness.search, FILE_ID, block_id, MODEL
    )
    assert harness.search.search_calls == []


def test_US_7_T_2_model_outage_is_a_502_and_is_not_cached(api) -> None:
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    llm = FakeLLM(error=anthropic.APIConnectionError(request=request))
    harness = api(llm, FakeSearch())

    response = get(harness)

    assert response.status_code == 502
    assert response.json() == {"detail": "The language model is unavailable."}
    harness.write_cache.assert_not_called()
    assert harness.search.close_calls == 1


@pytest.mark.parametrize("phase", ["cache_read", "line_search", "cache_write"])
def test_US_7_T_2_search_and_cache_failures_are_500_without_a_result(
    api, phase: str
) -> None:
    generated, _ = summarized()
    kwargs = {}
    search = FakeSearch()
    if phase == "cache_read":
        kwargs["read_error"] = RuntimeError("invalid cache")
    elif phase == "line_search":
        search.error = SearchConnectionError("N/A", "down", Exception("down"))
    else:
        kwargs["write_error"] = RuntimeError("write failed")
    harness = api(FakeLLM(generated), search, **kwargs)

    response = get(harness)

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    if phase != "cache_write":
        harness.write_cache.assert_not_called()
    assert harness.search.close_calls == 1
