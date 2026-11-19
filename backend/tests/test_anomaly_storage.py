"""Offline checks for the anomalies index, using the real bulk helper and a mocked transport."""

import json
from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from opensearchpy import OpenSearch, RequestError
from opensearchpy.helpers import BulkIndexError

from app.anomaly import BlockResult, index_anomalies, storage

REFRESHED = {"_shards": {"total": 1, "successful": 1, "failed": 0}}
ACKNOWLEDGED = {"acknowledged": True}


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Iterator[Mock]:
    client = OpenSearch("http://localhost:9200")
    request = Mock()
    monkeypatch.setattr(client.transport, "perform_request", request)
    monkeypatch.setattr(storage, "get_client", lambda: client)
    monkeypatch.setattr(client, "close", Mock(wraps=client.close))
    yield request
    client.close()


def block(block_id: str = "blk_1", *, flagged: bool = True) -> BlockResult:
    return BlockResult(block_id, 1.0 if flagged else 0.0, flagged, 3, 9, 4, "lookup-rule")


def bulk_success(count: int) -> dict[str, object]:
    return {"errors": False, "items": [{"index": {"status": 201}} for _ in range(count)]}


def test_creates_the_agreed_mapping_and_stores_one_document_per_block(
    transport: Mock,
) -> None:
    transport.side_effect = [False, ACKNOWLEDGED, bulk_success(1), REFRESHED]

    assert index_anomalies("file-a", [block("blk_-42")]) == 1

    create = transport.call_args_list[1]
    assert create.args == ("PUT", "/anomalies")
    assert create.kwargs["body"] == {
        "mappings": {
            "properties": {
                "file_id": {"type": "keyword"},
                "block_id": {"type": "keyword"},
                "score": {"type": "float"},
                "flagged": {"type": "boolean"},
                "first_line": {"type": "integer"},
                "last_line": {"type": "integer"},
                "line_count": {"type": "integer"},
                "model": {"type": "keyword"},
                "first_timestamp": {"type": "date"},
                "last_timestamp": {"type": "date"},
            }
        }
    }
    bulk = transport.call_args_list[2]
    metadata, document = map(json.loads, bulk.kwargs["body"].splitlines())
    assert metadata == {"index": {"_index": "anomalies", "_id": "file-a:blk_-42"}}
    assert document == {
        "file_id": "file-a",
        "block_id": "blk_-42",
        "score": 1.0,
        "flagged": True,
        "first_line": 3,
        "last_line": 9,
        "line_count": 4,
        "model": "lookup-rule",
    }
    assert transport.call_args_list[-1].args == ("POST", "/anomalies/_refresh")


def test_an_existing_index_is_not_recreated_and_large_uploads_are_batched(
    transport: Mock,
) -> None:
    transport.side_effect = [
        True,
        ACKNOWLEDGED,
        bulk_success(2000),
        bulk_success(1),
        REFRESHED,
    ]

    blocks = [block(f"blk_{n}") for n in range(2001)]
    assert index_anomalies("file-a", blocks) == 2001

    assert [call.args for call in transport.call_args_list] == [
        ("HEAD", "/anomalies"),
        ("PUT", "/anomalies/_mapping"),
        ("POST", "/_bulk"),
        ("POST", "/_bulk"),
        ("POST", "/anomalies/_refresh"),
    ]


def test_empty_input_does_not_contact_opensearch(transport: Mock) -> None:
    assert index_anomalies("file-a", []) == 0

    transport.assert_not_called()


def test_losing_the_creation_race_is_fine(transport: Mock) -> None:
    transport.side_effect = [
        False,
        RequestError(400, "resource_already_exists_exception"),
        ACKNOWLEDGED,
        bulk_success(1),
        REFRESHED,
    ]

    assert index_anomalies("file-a", [block()]) == 1


def test_other_creation_errors_propagate_and_the_client_is_closed(transport: Mock) -> None:
    transport.side_effect = [False, RequestError(400, "illegal_argument_exception")]

    with pytest.raises(RequestError):
        index_anomalies("file-a", [block()])

    storage.get_client().close.assert_called_once()
    assert transport.call_count == 2


def test_a_failed_bulk_item_is_an_error(transport: Mock) -> None:
    failed = {"errors": True, "items": [{"index": {"status": 400, "error": {"type": "x"}}}]}
    transport.side_effect = [True, ACKNOWLEDGED, failed]

    with pytest.raises((RuntimeError, BulkIndexError)):
        index_anomalies("file-a", [block()])


def test_a_failed_refresh_is_an_error(transport: Mock) -> None:
    transport.side_effect = [
        True,
        ACKNOWLEDGED,
        bulk_success(1),
        {"_shards": {"total": 1, "successful": 0, "failed": 1}},
    ]

    with pytest.raises(RuntimeError, match="refresh"):
        index_anomalies("file-a", [block()])
