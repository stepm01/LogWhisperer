"""The anomaly HTTP contract and retrieval, without OpenSearch or model files."""

from collections.abc import Iterator
from copy import deepcopy
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError, NotFoundError, OpenSearch

from app.api.anomalies import get_anomaly_reader
from app.main import app
from app.search import anomalies
from app.search.anomalies import build_anomalies_query, read_anomalies


def block(number: int = 1, *, score: float = 1.0, flagged: bool = True) -> dict:
    return {
        "block_id": f"blk_{number}", "score": score, "flagged": flagged,
        "first_line": number, "last_line": number + 9, "line_count": 4,
        "first_timestamp": "2008-11-09T20:36:10", "last_timestamp": "2008-11-09T20:36:30",
    }


@pytest.fixture
def api() -> Iterator[tuple[TestClient, Mock]]:
    reader = Mock(return_value=(0, "", []))
    app.dependency_overrides[get_anomaly_reader] = lambda: reader
    try:
        with TestClient(app) as client:
            yield client, reader
    finally:
        app.dependency_overrides.pop(get_anomaly_reader)


def test_defaults_and_exact_frontend_response_shape(api: tuple[TestClient, Mock]) -> None:
    client, reader = api
    item = block(score=0.1, flagged=True)  # The stored verdict is authoritative.
    reader.return_value = (123, "rank-based-model", [{**item, "file_id": "file-a", "model": "rank-based-model"}])

    response = client.get("/api/anomalies", params={"file_id": "file-a"})

    assert response.status_code == 200
    assert response.json() == {
        "total": 123, "page": 1, "page_size": 50,
        "model": "rank-based-model", "items": [item],
    }
    reader.assert_called_once_with("file-a", 1, 50, True)


@pytest.mark.parametrize("flagged_only", [True, False])
@pytest.mark.parametrize("page,page_size", [(1, 1), (2, 50), (501, 200)])
def test_parameters_reach_reader(api, flagged_only, page, page_size) -> None:
    client, reader = api
    response = client.get("/api/anomalies", params={
        "file_id": "file-a", "flagged_only": str(flagged_only).lower(),
        "page": page, "page_size": page_size,
    })
    assert response.status_code == 200
    assert response.json() == {
        "total": 0, "model": "", "items": [], "page": page, "page_size": page_size,
    }
    reader.assert_called_once_with("file-a", page, page_size, flagged_only)


@pytest.mark.parametrize("model", ["", "known-model"])
def test_empty_response_preserves_reader_model_name(api, model) -> None:
    client, reader = api
    reader.return_value = (0, model, [])
    response = client.get("/api/anomalies", params={"file_id": "unknown-or-unflagged"})
    assert response.json() == {
        "total": 0, "page": 1, "page_size": 50, "model": model, "items": [],
    }


@pytest.mark.parametrize("params", [
    {},
    {"file_id": "file-a", "page": 0},
    {"file_id": "file-a", "page": -1},
    {"file_id": "file-a", "page": "invalid"},
    {"file_id": "file-a", "page_size": 0},
    {"file_id": "file-a", "page_size": 201},
    {"file_id": "file-a", "page_size": "invalid"},
    {"file_id": "file-a", "flagged_only": "invalid"},
])
def test_bad_parameters_fail_before_search(api, params) -> None:
    client, reader = api
    response = client.get("/api/anomalies", params=params)
    assert response.status_code == 422
    assert "detail" in response.json()
    reader.assert_not_called()


@pytest.mark.parametrize("error", [ConnectionError("N/A", "offline"), RuntimeError("partial results")])
def test_search_errors_use_fastapi_default_shape(api, error) -> None:
    client, reader = api
    reader.side_effect = error
    response = client.get("/api/anomalies", params={"file_id": "file-a"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


@pytest.mark.parametrize("flagged_only", [True, False])
def test_query_scopes_hits_and_model_to_the_file_with_stable_ties(flagged_only) -> None:
    body = build_anomalies_query("file-a", flagged_only)
    assert body["query"] == {"term": {"file_id": "file-a"}}
    assert body["sort"] == [{"score": "desc"}, {"block_id": "asc"}]
    assert body["track_total_hits"] is True
    assert set(body["_source"]) == set(block())
    assert body["aggs"] == {"model": {"terms": {"field": "model", "size": 1}}}
    if flagged_only:
        # This filters hits without hiding the file's model when no flags match.
        assert body["post_filter"] == {"term": {"flagged": True}}
    else:
        assert "post_filter" not in body


def test_queries_are_independent_and_do_not_mutate_global_fields() -> None:
    original = deepcopy(build_anomalies_query("file-a"))
    changed = build_anomalies_query("file-a")
    changed["query"]["term"]["file_id"] = "file-b"
    changed["sort"][0]["score"] = "asc"
    changed["_source"].clear()
    changed["aggs"]["model"]["terms"]["size"] = 100
    assert build_anomalies_query("file-a") == original
    assert set(anomalies.ITEM_FIELDS) == set(block())


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Iterator[Mock]:
    client = OpenSearch("http://localhost:9200")
    request = Mock()
    monkeypatch.setattr(client.transport, "perform_request", request)
    monkeypatch.setattr(anomalies, "get_client", lambda: client)
    monkeypatch.setattr(client, "close", Mock(wraps=client.close))
    yield request
    client.close()


def result(total: int, numbers: list[int], model: str = "lookup-rule", *, sources: bool = True) -> dict:
    return {
        "timed_out": False, "_shards": {"failed": 0},
        "hits": {
            "total": {"value": total, "relation": "eq"},
            "hits": [{"sort": [1.0, f"blk_{n}"], **({"_source": block(n)} if sources else {})} for n in numbers],
        },
        "aggregations": {"model": {"buckets": [{"key": model}] if model else []}},
    }


@pytest.mark.parametrize("page,total,numbers,model", [
    (1, 5, [1, 2], "lookup-rule"),
    (3, 5, [5], "lookup-rule"),
    (4, 5, [], "lookup-rule"),
    (1, 0, [], ""),
    (1, 0, [], "known-model-with-no-flags"),
])
def test_first_last_empty_and_out_of_range_pages(transport, page, total, numbers, model) -> None:
    transport.return_value = result(total, numbers, model)
    assert read_anomalies("file-a", page, 2) == (total, model, [block(n) for n in numbers])
    call = transport.call_args.kwargs
    assert call["body"] == {**build_anomalies_query("file-a"), "from": (page - 1) * 2, "size": 2}
    assert call["params"]["allow_partial_search_results"] == b"false"
    transport.assert_called_once()
    anomalies.get_client().close.assert_called_once()


def test_page_at_result_window_boundary_uses_one_request(transport) -> None:
    transport.return_value = result(10000, [10000])
    assert read_anomalies("file-a", 200, 50)[2] == [block(10000)]
    assert transport.call_args.kwargs["body"]["from"] == 9950
    transport.assert_called_once()


@pytest.mark.parametrize("flagged_only", [True, False])
def test_deep_pages_seek_with_score_and_block_id_and_keep_the_same_filters(transport, monkeypatch, flagged_only) -> None:
    monkeypatch.setattr(anomalies, "RESULT_WINDOW", 4)
    first_seek = result(10, [1, 2, 3, 4], sources=False)
    second_seek = result(10, [5, 6, 7, 8], sources=False)
    page_result = result(10, [9, 10])
    # OpenSearch omits totals when track_total_hits is false.
    for data in (first_seek, second_seek, page_result):
        data["hits"].pop("total")
        data.pop("aggregations")
    transport.side_effect = [result(10, []), first_seek, second_seek, page_result]

    assert read_anomalies("file-a", 5, 2, flagged_only) == (10, "lookup-rule", [block(9), block(10)])

    count, seek1, seek2, page = [c.kwargs["body"] for c in transport.call_args_list]
    assert count == {**build_anomalies_query("file-a", flagged_only), "size": 0}
    for body in (seek1, seek2, page):
        assert body["query"] == count["query"]
        assert body.get("post_filter") == count.get("post_filter")
        assert body["sort"] == [{"score": "desc"}, {"block_id": "asc"}]
        assert body["track_total_hits"] is False
        assert "aggs" not in body
    assert seek1["_source"] is False and seek1["size"] == 4
    assert "search_after" not in seek1
    assert seek2["search_after"] == [1.0, "blk_4"]
    assert page["search_after"] == [1.0, "blk_8"]
    assert page["size"] == 2
    assert set(page["_source"]) == set(block())


def test_arbitrarily_large_empty_page_only_counts_without_seeking(transport) -> None:
    transport.return_value = result(12000, [])
    assert read_anomalies("file-a", 10**20, 200) == (12000, "lookup-rule", [])
    transport.assert_called_once()
    assert transport.call_args.kwargs["body"]["size"] == 0


def test_a_file_changing_during_seek_fails_instead_of_looping(transport, monkeypatch) -> None:
    monkeypatch.setattr(anomalies, "RESULT_WINDOW", 4)
    transport.side_effect = [result(10, []), result(10, [], sources=False)]
    with pytest.raises(RuntimeError, match="changed during pagination"):
        read_anomalies("file-a", 3, 2)
    anomalies.get_client().close.assert_called_once()


def test_missing_index_returns_the_agreed_empty_response(transport) -> None:
    transport.side_effect = NotFoundError(404, "index_not_found_exception", {})
    assert read_anomalies("file-a", 1, 50) == (0, "", [])
    anomalies.get_client().close.assert_called_once()


@pytest.mark.parametrize("error", [ConnectionError("N/A", "offline"), NotFoundError(404, "other_missing", {})])
def test_other_search_failures_propagate_and_close_the_client(transport, error) -> None:
    transport.side_effect = error
    with pytest.raises(type(error)):
        read_anomalies("file-a", 1, 50)
    anomalies.get_client().close.assert_called_once()


@pytest.mark.parametrize("phase,problem", [
    (phase, problem)
    for phase in ("normal", "deep_count", "deep_seek", "deep_page")
    for problem in ("timeout", "failed_shard", "inexact_count")
    if problem != "inexact_count" or phase in {"normal", "deep_count"}
])
def test_partial_results_are_rejected_in_every_retrieval_phase(transport, monkeypatch, problem, phase) -> None:
    monkeypatch.setattr(anomalies, "RESULT_WINDOW", 4)
    bad = result(10, [5, 6])
    if problem == "timeout":
        bad["timed_out"] = True
    elif problem == "failed_shard":
        bad["_shards"]["failed"] = 1
    else:
        bad["hits"]["total"]["relation"] = "gte"
    responses = {
        "normal": [bad],
        "deep_count": [bad],
        "deep_seek": [result(10, []), bad],
        "deep_page": [result(10, []), result(10, [1, 2, 3, 4], sources=False), bad],
    }
    transport.side_effect = responses[phase]
    with pytest.raises(RuntimeError, match="incomplete anomaly results"):
        read_anomalies("file-a", 1 if phase == "normal" else 3, 2)
    anomalies.get_client().close.assert_called_once()
