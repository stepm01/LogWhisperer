"""Offline retrieval tests using a real client with HTTP dispatch mocked."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock

import pytest
from opensearchpy import ConnectionError, NotFoundError, OpenSearch

from app.models import LogLine
from app.parsing import parse_line
from app.search import retrieval
from app.search.queries import LogFilters, build_logs_query
from app.search.retrieval import read_logs


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Iterator[Mock]:
    client = OpenSearch("http://localhost:9200")
    request = Mock()
    monkeypatch.setattr(client.transport, "perform_request", request)
    monkeypatch.setattr(retrieval, "get_client", lambda: client)
    monkeypatch.setattr(client, "close", Mock(wraps=client.close))
    yield request
    client.close()


def line(number: int) -> LogLine:
    return LogLine(
        file_id="file-a",
        **parse_line(
            "081109 203615 148 INFO dfs.DataNode: Receiving blk_-42\n", number
        ).model_dump(),
    )


def result(total: int, numbers: list[int], *, sources: bool = True) -> dict[str, Any]:
    return {
        "timed_out": False,
        "_shards": {"failed": 0},
        "hits": {
            "total": {"value": total, "relation": "eq"},
            "hits": [
                {
                    "sort": [number],
                    **(
                        {"_source": line(number).model_dump(mode="json")}
                        if sources
                        else {}
                    ),
                }
                for number in numbers
            ],
        },
    }


def test_query_builder_is_pure_and_scopes_sorts_and_counts() -> None:
    query = build_logs_query("file-a")
    assert query == {
        "query": {"bool": {"filter": [{"term": {"file_id": "file-a"}}]}},
        "sort": [{"line_no": "asc"}],
        "track_total_hits": True,
    }
    query["query"]["bool"]["filter"].clear()
    assert build_logs_query("file-b")["query"]["bool"]["filter"] == [
        {"term": {"file_id": "file-b"}}
    ]


@pytest.mark.parametrize(
    "page,total,numbers",
    [
        (1, 5, [1, 2]),
        (3, 5, [5]),
        (4, 5, []),
        (1, 0, []),
    ],
)
def test_first_last_out_of_range_and_unknown_file(
    transport: Mock, page: int, total: int, numbers: list[int]
) -> None:
    transport.return_value = result(total, numbers)

    count, items = read_logs("file-a", page, 2)

    assert count == total
    assert items == [line(number) for number in numbers]
    body = transport.call_args.kwargs["body"]
    assert body["from"] == (page - 1) * 2
    assert body["size"] == 2
    assert body["query"] == {"bool": {"filter": [{"term": {"file_id": "file-a"}}]}}
    assert body["sort"] == [{"line_no": "asc"}]
    assert body["track_total_hits"] is True
    assert transport.call_count == 1
    retrieval.get_client().close.assert_called_once()


def test_page_ending_at_result_window_uses_one_request(transport: Mock) -> None:
    transport.return_value = result(100_000, list(range(9951, 10_001)))

    total, items = read_logs("file-a", 200, 50)

    assert total == 100_000
    assert [item.line_no for item in items] == list(range(9951, 10_001))
    assert transport.call_args.kwargs["body"]["from"] == 9950
    assert transport.call_count == 1


@pytest.mark.parametrize(
    "filters",
    [
        LogFilters(),
        LogFilters(
            q="Receiving",
            level=("INFO",),
            start=datetime(2008, 11, 9, 20, 36, tzinfo=UTC),
            end=datetime(2008, 11, 9, 20, 37, tzinfo=UTC),
        ),
    ],
)
def test_deep_page_seeks_using_returned_sort_values(
    transport: Mock, monkeypatch: pytest.MonkeyPatch, filters: LogFilters
) -> None:
    # A small window makes multiple seek batches easy to inspect. Sparse line
    # numbers ensure the cursor follows results rather than assuming contiguity.
    monkeypatch.setattr(retrieval, "RESULT_WINDOW", 4)
    transport.side_effect = [
        result(10, []),
        result(10, [10, 20, 30, 40], sources=False),
        result(10, [50, 60], sources=False),
        result(10, [70, 80]),
    ]

    total, items = read_logs("file-a", 4, 2, filters)

    assert total == 10
    assert [item.line_no for item in items] == [70, 80]
    bodies = [call.kwargs["body"] for call in transport.call_args_list]
    assert [body["size"] for body in bodies] == [0, 4, 2, 2]
    assert [body.get("search_after") for body in bodies] == [None, None, [40], [60]]
    assert all("from" not in body for body in bodies)
    assert all(body["_source"] is False for body in bodies[1:3])
    assert all(body["track_total_hits"] is False for body in bodies[1:])
    assert all(body["query"] == bodies[0]["query"] for body in bodies)


def test_filtered_total_and_constraints_are_used_for_shallow_page(
    transport: Mock,
) -> None:
    filters = LogFilters(
        q=" Receiving ",
        level=("WARN", "ERROR"),
        start=datetime(2008, 11, 9, 20, 36, tzinfo=UTC),
        end=datetime(2008, 11, 9, 20, 37, tzinfo=UTC),
    )
    transport.return_value = result(2, [1, 2])

    total, items = read_logs("file-a", 1, 50, filters)

    assert total == 2
    assert [item.line_no for item in items] == [1, 2]
    assert transport.call_args.kwargs["body"]["query"] == {
        "bool": {
            "must": [
                {"multi_match": {"query": "Receiving", "fields": ["message", "raw"]}}
            ],
            "filter": [
                {"term": {"file_id": "file-a"}},
                {"terms": {"level": ["WARN", "ERROR"]}},
                {
                    "range": {
                        "timestamp": {
                            "gte": "2008-11-09T20:36:00+00:00",
                            "lte": "2008-11-09T20:37:00+00:00",
                        }
                    }
                },
            ],
        }
    }


def test_huge_out_of_range_page_only_counts(transport: Mock) -> None:
    transport.return_value = result(100_000, [])

    assert read_logs("file-a", 10**30, 200) == (100_000, [])

    assert transport.call_count == 1
    assert transport.call_args.kwargs["body"]["size"] == 0
    assert "from" not in transport.call_args.kwargs["body"]


def test_exhausted_seek_does_not_loop(transport: Mock) -> None:
    transport.side_effect = [result(100_000, []), result(100_000, [])]

    assert read_logs("file-a", 201, 50) == (100_000, [])

    assert transport.call_count == 2


def test_missing_index_returns_empty_page(transport: Mock) -> None:
    transport.side_effect = NotFoundError(404, "index_not_found_exception")

    assert read_logs("unknown", 1, 50) == (0, [])

    retrieval.get_client().close.assert_called_once()


@pytest.mark.parametrize(
    "error",
    [
        NotFoundError(404, "other_missing_resource"),
        ConnectionError("N/A", "unavailable"),
    ],
)
def test_other_errors_propagate_and_close(transport: Mock, error: Exception) -> None:
    transport.side_effect = error

    with pytest.raises(type(error)) as caught:
        read_logs("file-a", 1, 50)

    assert caught.value is error
    retrieval.get_client().close.assert_called_once()


@pytest.mark.parametrize("timed_out,failed", [(True, 0), (False, 1)])
def test_partial_searches_are_rejected(
    transport: Mock, timed_out: bool, failed: int
) -> None:
    response = result(2, [1, 2])
    response["timed_out"] = timed_out
    response["_shards"]["failed"] = failed
    transport.return_value = response

    with pytest.raises(RuntimeError, match="incomplete log results"):
        read_logs("file-a", 1, 50)
