"""US-5-T-2: when each block happened, from scoring to GET /api/anomalies."""

import json
from collections.abc import Iterator, Sequence
from datetime import datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from opensearchpy import OpenSearch

from app.anomaly import BlockResult, BlockScore, index_anomalies, score_blocks, storage
from app.api.anomalies import get_anomaly_reader
from app.main import app
from app.models import ParsedLine
from app.search import anomalies
from app.search.anomalies import ITEM_FIELDS, build_anomalies_query, read_anomalies

REFRESHED = {"_shards": {"total": 1, "successful": 1, "failed": 0}}
ACKNOWLEDGED = {"acknowledged": True}
DATE_FIELDS = {
    "first_timestamp": {"type": "date"},
    "last_timestamp": {"type": "date"},
}


class FakeModel:
    name = "fake"

    def score(self, sequences: Sequence[Sequence[str]]) -> list[BlockScore]:
        return [BlockScore(0.0, False) for _ in sequences]


def at(second: int | None) -> datetime | None:
    return None if second is None else datetime(2008, 11, 9, 20, 36, second)


def line(line_no: int, second: int | None, block_ids: list[str]) -> ParsedLine:
    return ParsedLine(
        line_no=line_no,
        timestamp=at(second),
        pid=None,
        level=None,
        component=None,
        message=None,
        raw=f"line {line_no}",
        parsed=second is not None,
        block_ids=block_ids,
        event_id="E5",
    )


def by_block(lines: list[ParsedLine]) -> dict[str, BlockResult]:
    return {block.block_id: block for block in score_blocks(lines, FakeModel())}


def result(**overrides: object) -> BlockResult:
    fields = {
        "block_id": "blk_1",
        "score": 1.0,
        "flagged": True,
        "first_line": 3,
        "last_line": 9,
        "line_count": 4,
        "model": "lookup-rule",
    }
    return BlockResult(**(fields | overrides))


# 1-3: scoring


def test_US_5_T_2_a_block_takes_the_times_of_its_first_and_last_lines() -> None:
    # Out of order on purpose: line_no, not the order of the input, decides.
    lines = [line(9, 30, ["blk_1"]), line(2, 10, ["blk_1"]), line(5, 20, ["blk_1"])]

    block = by_block(lines)["blk_1"]

    assert block.first_timestamp == at(10)
    assert block.last_timestamp == at(30)


def test_US_5_T_2_an_unparsed_first_line_does_not_hide_the_start_time() -> None:
    lines = [line(1, None, ["blk_1"]), line(2, 15, ["blk_1"]), line(3, 25, ["blk_1"])]

    block = by_block(lines)["blk_1"]

    assert block.first_timestamp == at(15)
    assert block.last_timestamp == at(25)


def test_US_5_T_2_no_timestamped_line_gives_none_and_one_gives_equal_values() -> None:
    blocks = by_block(
        [
            line(1, None, ["blk_none"]),
            line(2, None, ["blk_none"]),
            line(3, 40, ["blk_one"]),
            line(4, None, ["blk_one"]),
        ]
    )

    assert blocks["blk_none"].first_timestamp is None
    assert blocks["blk_none"].last_timestamp is None
    assert blocks["blk_one"].first_timestamp == at(40)
    assert blocks["blk_one"].last_timestamp == at(40)


# 4-6: storage


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch) -> Iterator[Mock]:
    client = OpenSearch("http://localhost:9200")
    request = Mock()
    monkeypatch.setattr(client.transport, "perform_request", request)
    monkeypatch.setattr(storage, "get_client", lambda: client)
    yield request
    client.close()


def bulk_success(count: int) -> dict[str, object]:
    return {"errors": False, "items": [{"index": {"status": 201}} for _ in range(count)]}


def test_US_5_T_2_a_new_index_is_created_with_date_fields(transport: Mock) -> None:
    transport.side_effect = [False, ACKNOWLEDGED, bulk_success(1), REFRESHED]

    index_anomalies("file-a", [result()])

    create = transport.call_args_list[1]
    assert create.args == ("PUT", "/anomalies")
    properties = create.kwargs["body"]["mappings"]["properties"]
    assert {name: properties[name] for name in DATE_FIELDS} == DATE_FIELDS


def test_US_5_T_2_an_existing_index_gets_the_date_fields_before_indexing(
    transport: Mock,
) -> None:
    transport.side_effect = [True, ACKNOWLEDGED, bulk_success(1), REFRESHED]

    index_anomalies("file-a", [result()])

    calls = [call.args for call in transport.call_args_list]
    assert calls == [
        ("HEAD", "/anomalies"),
        ("PUT", "/anomalies/_mapping"),
        ("POST", "/_bulk"),
        ("POST", "/anomalies/_refresh"),
    ]
    assert transport.call_args_list[1].kwargs["body"] == {"properties": DATE_FIELDS}


def test_US_5_T_2_an_unacknowledged_mapping_update_is_an_error(transport: Mock) -> None:
    transport.side_effect = [True, {"acknowledged": False}]

    with pytest.raises(RuntimeError, match="mapping"):
        index_anomalies("file-a", [result()])


def test_US_5_T_2_timestamps_are_written_as_iso_strings_and_none_is_left_out(
    transport: Mock,
) -> None:
    transport.side_effect = [True, ACKNOWLEDGED, bulk_success(2), REFRESHED]

    index_anomalies(
        "file-a",
        [
            result(block_id="blk_1", first_timestamp=at(10), last_timestamp=at(30)),
            result(block_id="blk_2"),
        ],
    )

    documents = [
        json.loads(row) for row in transport.call_args_list[2].kwargs["body"].splitlines()
    ][1::2]
    assert documents[0]["first_timestamp"] == "2008-11-09T20:36:10"
    assert documents[0]["last_timestamp"] == "2008-11-09T20:36:30"
    assert "first_timestamp" not in documents[1]
    assert "last_timestamp" not in documents[1]


# 7: retrieval


def test_US_5_T_2_retrieval_asks_for_and_returns_both_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored = {
        "block_id": "blk_1", "score": 1.0, "flagged": True, "first_line": 3,
        "last_line": 9, "line_count": 4,
        "first_timestamp": "2008-11-09T20:36:10", "last_timestamp": "2008-11-09T20:36:30",
    }
    client = Mock()
    client.search.return_value = {
        "timed_out": False,
        "_shards": {"failed": 0},
        "hits": {"total": {"value": 1, "relation": "eq"}, "hits": [{"_source": stored}]},
        "aggregations": {"model": {"buckets": [{"key": "lookup-rule"}]}},
    }
    monkeypatch.setattr(anomalies, "get_client", lambda: client)

    total, model, items = read_anomalies("file-a", 1, 50)

    assert {"first_timestamp", "last_timestamp"} <= set(ITEM_FIELDS)
    assert set(build_anomalies_query("file-a")["_source"]) >= {
        "first_timestamp",
        "last_timestamp",
    }
    assert (total, model, items) == (1, "lookup-rule", [stored])


# 8-9: HTTP


@pytest.fixture
def api() -> Iterator[tuple[TestClient, Mock]]:
    reader = Mock(return_value=(0, "", []))
    app.dependency_overrides[get_anomaly_reader] = lambda: reader
    try:
        with TestClient(app) as client:
            yield client, reader
    finally:
        app.dependency_overrides.pop(get_anomaly_reader)


def item(**extra: object) -> dict[str, object]:
    return {
        "block_id": "blk_1", "score": 1.0, "flagged": True,
        "first_line": 3, "last_line": 9, "line_count": 4, **extra,
    }


def test_US_5_T_2_the_endpoint_returns_both_times_and_null_for_old_documents(
    api: tuple[TestClient, Mock],
) -> None:
    client, reader = api
    reader.return_value = (
        2,
        "lookup-rule",
        [
            item(first_timestamp="2008-11-09T20:36:10", last_timestamp="2008-11-09T20:36:30"),
            item(block_id="blk_old"),  # stored before this change: no time fields
        ],
    )

    response = client.get("/api/anomalies", params={"file_id": "file-a"})

    assert response.status_code == 200
    new, old = response.json()["items"]
    assert new["first_timestamp"] == "2008-11-09T20:36:10"
    assert new["last_timestamp"] == "2008-11-09T20:36:30"
    assert old["first_timestamp"] is None
    assert old["last_timestamp"] is None


def test_US_5_T_2_the_other_endpoint_fields_and_parameters_are_unchanged(
    api: tuple[TestClient, Mock],
) -> None:
    client, reader = api
    reader.return_value = (123, "lookup-rule", [item()])

    response = client.get(
        "/api/anomalies",
        params={"file_id": "file-a", "flagged_only": "false", "page": 2, "page_size": 10},
    )

    body = response.json()
    assert (body["total"], body["page"], body["page_size"], body["model"]) == (
        123, 2, 10, "lookup-rule",
    )
    assert set(body["items"][0]) == {
        "block_id", "score", "flagged", "first_line", "last_line", "line_count",
        "first_timestamp", "last_timestamp",
    }
    assert {k: v for k, v in body["items"][0].items() if "timestamp" not in k} == item()
    reader.assert_called_once_with("file-a", 2, 10, False)
