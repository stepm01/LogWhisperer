"""Offline indexing checks using the real bulk helper and a mocked transport."""

import json
from collections.abc import Iterator
from datetime import datetime
from unittest.mock import Mock

import pytest
from opensearchpy import ConnectionError, OpenSearch, RequestError
from opensearchpy.helpers import BulkIndexError

from app.models import ParsedLine
from app.parsing import parse_bgl_line
from app.search import client as search_client
from app.search import index_lines, indexing

REFRESHED = {"_shards": {"total": 1, "successful": 1, "failed": 0}}
ACKNOWLEDGED = {"acknowledged": True}


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Iterator[Mock]:
    """Replace only HTTP dispatch; client serialization and batching stay real."""
    client = OpenSearch("http://localhost:9200")
    request = Mock()
    monkeypatch.setattr(client.transport, "perform_request", request)
    monkeypatch.setattr(indexing, "get_client", lambda: client)
    monkeypatch.setattr(client, "close", Mock(wraps=client.close))
    yield request
    client.close()


def make_line(line_no: int = 1) -> ParsedLine:
    return ParsedLine(
        line_no=line_no,
        timestamp=datetime(2008, 11, 9, 20, 36, 15),
        pid=148,
        level="INFO",
        component="dfs.DataNode$PacketResponder",
        message="Receiving blk_-42",
        raw="081109 203615 148 INFO dfs.DataNode$PacketResponder: Receiving blk_-42\n",
        parsed=True,
        block_ids=["blk_-42"],
        event_id="E5",
    )


def bulk_success(count: int) -> dict[str, object]:
    return {
        "errors": False,
        "items": [{"index": {"status": 201}} for _ in range(count)],
    }


def test_creates_exact_mapping_and_indexes_json_without_changing_input(
    transport: Mock,
) -> None:
    line = make_line(7)
    before = line.model_dump()
    transport.side_effect = [False, {"acknowledged": True}, bulk_success(1), REFRESHED]

    assert index_lines("file-a", [line]) == 1

    create = transport.call_args_list[1]
    assert create.args == ("PUT", "/logs")
    assert create.kwargs["body"] == {
        "mappings": {
            "properties": {
                "file_id": {"type": "keyword"},
                "line_no": {"type": "integer"},
                "timestamp": {"type": "date"},
                "pid": {"type": "integer"},
                "level": {"type": "keyword"},
                "component": {"type": "keyword"},
                "message": {"type": "text"},
                "raw": {"type": "text"},
                "parsed": {"type": "boolean"},
                "block_ids": {"type": "keyword"},
                "event_id": {"type": "keyword"},
            }
        }
    }
    bulk = transport.call_args_list[2]
    metadata, document = map(json.loads, bulk.kwargs["body"].splitlines())
    assert metadata == {"index": {"_index": "logs", "_id": "file-a:7"}}
    assert document == {
        **before,
        "timestamp": "2008-11-09T20:36:15",
        "file_id": "file-a",
    }
    assert bulk.kwargs["params"]["refresh"] == b"false"
    assert transport.call_args_list[-1].args == ("POST", "/logs/_refresh")
    assert line.model_dump() == before


def test_existing_index_batches_4001_lines_then_refreshes_once(transport: Mock) -> None:
    transport.side_effect = [
        True,
        ACKNOWLEDGED,
        bulk_success(2000),
        bulk_success(2000),
        bulk_success(1),
        REFRESHED,
    ]

    assert index_lines("file-a", [make_line(n) for n in range(1, 4002)]) == 4001

    assert [call.args for call in transport.call_args_list] == [
        ("HEAD", "/logs"),
        ("PUT", "/logs/_mapping"),
        ("POST", "/_bulk"),
        ("POST", "/_bulk"),
        ("POST", "/_bulk"),
        ("POST", "/logs/_refresh"),
    ]
    assert transport.call_args_list[1].kwargs["body"] == {
        "properties": {"event_id": {"type": "keyword"}}
    }
    for call, size in zip(transport.call_args_list[2:5], [2000, 2000, 1], strict=True):
        assert len(call.kwargs["body"].splitlines()) == size * 2


def test_preserves_unparsed_raw_and_null_fields(transport: Mock) -> None:
    line = ParsedLine(
        line_no=2,
        timestamp=None,
        pid=None,
        level=None,
        component=None,
        message=None,
        raw="malformed log\r\n",
        parsed=False,
    )
    transport.side_effect = [True, ACKNOWLEDGED, bulk_success(1), REFRESHED]

    assert index_lines("file-b", [line]) == 1

    document = json.loads(transport.call_args_list[2].kwargs["body"].splitlines()[1])
    assert document == {
        "file_id": "file-b",
        "line_no": 2,
        "timestamp": None,
        "pid": None,
        "level": None,
        "component": None,
        "message": None,
        "raw": "malformed log\r\n",
        "parsed": False,
        "block_ids": [],
        "event_id": None,
    }


def test_US_8_T_2_AC6_bulk_serialization_preserves_bgl_id_and_other_fields(
    transport: Mock,
) -> None:
    raw = (
        "1117838570 2005.06.03 R02-M1-N0-C:J12-U11 "
        "2005-06-03-15.42.50.675872 R02-M1-N0-C:J12-U11 RAS KERNEL INFO "
        "rts internal error"
    )
    line = parse_bgl_line(raw, 7)
    before = line.model_dump()
    transport.side_effect = [True, ACKNOWLEDGED, bulk_success(1), REFRESHED]

    assert index_lines("bgl-file", [line]) == 1

    metadata, document = map(
        json.loads, transport.call_args_list[2].kwargs["body"].splitlines()
    )
    assert metadata["index"]["_id"] == "bgl-file:7"
    assert document == {
        **line.model_dump(mode="json"),
        "file_id": "bgl-file",
    }
    assert document["event_id"] == "B107"
    assert document["timestamp"] == "2005-06-03T15:42:50.675872"
    assert document["block_ids"] == ["bgl_node_R02-M1-N0-C:J12-U11"]
    assert line.model_dump() == before


def test_ids_isolate_files_and_are_stable_on_retry(transport: Mock) -> None:
    transport.side_effect = [
        response
        for _ in range(3)
        for response in [True, ACKNOWLEDGED, bulk_success(1), REFRESHED]
    ]
    for file_id in ["file-a", "file-b", "file-a"]:
        assert index_lines(file_id, [make_line()]) == 1

    ids = [
        json.loads(call.kwargs["body"].splitlines()[0])["index"]["_id"]
        for call in transport.call_args_list
        if call.args == ("POST", "/_bulk")
    ]
    assert ids == ["file-a:1", "file-b:1", "file-a:1"]


def test_empty_input_does_not_create_a_client(monkeypatch: pytest.MonkeyPatch) -> None:
    factory = Mock(side_effect=AssertionError("OpenSearch must not be contacted"))
    monkeypatch.setattr(indexing, "get_client", factory)

    assert index_lines("empty", []) == 0
    factory.assert_not_called()


def test_concurrent_index_creation_is_allowed(transport: Mock) -> None:
    transport.side_effect = [
        False,
        RequestError(400, "resource_already_exists_exception"),
        ACKNOWLEDGED,
        bulk_success(1),
        REFRESHED,
    ]

    assert index_lines("file-a", [make_line()]) == 1
    assert transport.call_args_list[2].args == ("PUT", "/logs/_mapping")


@pytest.mark.parametrize(
    "failure",
    [
        {"acknowledged": False},
        RequestError(400, "illegal_argument_exception"),
    ],
)
def test_mapping_update_failure_stops_before_bulk_and_closes_client(
    transport: Mock, failure: object
) -> None:
    transport.side_effect = [True, failure]

    with pytest.raises((RuntimeError, RequestError)):
        index_lines("file-a", [make_line()])

    assert [call.args for call in transport.call_args_list] == [
        ("HEAD", "/logs"),
        ("PUT", "/logs/_mapping"),
    ]
    indexing.get_client().close.assert_called_once()


def test_other_creation_errors_propagate_and_close_client(transport: Mock) -> None:
    error = RequestError(400, "mapper_parsing_exception")
    transport.side_effect = [False, error]

    with pytest.raises(RequestError) as caught:
        index_lines("file-a", [make_line()])

    assert caught.value is error
    indexing.get_client().close.assert_called_once()
    assert transport.call_count == 2


def test_partial_bulk_failure_propagates_without_reporting_success(
    transport: Mock,
) -> None:
    transport.side_effect = [
        True,
        ACKNOWLEDGED,
        {
            "errors": True,
            "items": [
                {"index": {"status": 201}},
                {
                    "index": {
                        "status": 400,
                        "error": {"type": "mapper_parsing_exception"},
                    }
                },
            ],
        },
    ]

    with pytest.raises(BulkIndexError):
        index_lines("file-a", [make_line(1), make_line(2)])

    assert transport.call_count == 3
    indexing.get_client().close.assert_called_once()


def test_transport_failure_propagates(transport: Mock) -> None:
    error = ConnectionError("N/A", "unavailable")
    transport.side_effect = [True, ACKNOWLEDGED, error]

    with pytest.raises(ConnectionError) as caught:
        index_lines("file-a", [make_line()])

    assert caught.value is error
    assert transport.call_count == 3


def test_incomplete_bulk_response_is_rejected(transport: Mock) -> None:
    transport.side_effect = [True, ACKNOWLEDGED, bulk_success(1)]

    with pytest.raises(RuntimeError, match="Only 1 of 2"):
        index_lines("file-a", [make_line(1), make_line(2)])

    assert transport.call_count == 3


@pytest.mark.parametrize(
    "failure",
    [
        RequestError(500, "refresh failed"),
        {"_shards": {"total": 2, "successful": 1, "failed": 1}},
    ],
)
def test_refresh_failure_does_not_report_success(
    transport: Mock, failure: object
) -> None:
    transport.side_effect = [True, ACKNOWLEDGED, bulk_success(1), failure]

    with pytest.raises((RequestError, RuntimeError)):
        index_lines("file-a", [make_line()])


@pytest.mark.parametrize("url", [None, "http://opensearch:9200"])
def test_client_reads_url_without_connecting(
    monkeypatch: pytest.MonkeyPatch, url: str | None
) -> None:
    if url is None:
        monkeypatch.delenv("OPENSEARCH_URL", raising=False)
    else:
        monkeypatch.setenv("OPENSEARCH_URL", url)
    constructor = Mock()
    monkeypatch.setattr(search_client, "OpenSearch", constructor)

    assert search_client.get_client() is constructor.return_value

    assert constructor.call_args.kwargs["hosts"] == [url or "http://localhost:9200"]
