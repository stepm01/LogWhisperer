"""US-5-T-6: the `flagged` count on each bucket of GET /api/logs/histogram.

OpenSearch is replaced by a fake client that answers the range lookup, the line
histogram and the anomalies search in that order, so no search service is needed.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError as SearchConnectionError
from opensearchpy import NotFoundError

from app.api.histogram import get_histogram_reader
from app.main import app
from app.search.histogram import (
    BUCKET_FORMAT,
    build_flagged_query,
    parse_flagged,
    read_histogram_with,
)
from app.search.queries import LogFilters

FILE_ID = "file-a"
T0 = datetime(2008, 11, 9, 20, 30, tzinfo=UTC)
COMPLETE = {"timed_out": False, "_shards": {"total": 1, "successful": 1, "failed": 0}}
TIMED_OUT = {"timed_out": True}
FAILED_SHARD = {"_shards": {"total": 2, "successful": 1, "failed": 1}}


def range_response(first: datetime | None, last: datetime | None) -> dict:
    def value(moment: datetime | None) -> float | None:
        return None if moment is None else moment.timestamp() * 1000

    return {
        **COMPLETE,
        "aggregations": {"first": {"value": value(first)}, "last": {"value": value(last)}},
    }


def line_bucket(start: str, **levels: int) -> dict:
    return {
        "key_as_string": start,
        "doc_count": sum(levels.values()),
        "levels": {"buckets": [{"key": k, "doc_count": v} for k, v in levels.items()]},
    }


def lines_response(*buckets: dict) -> dict:
    return {**COMPLETE, "aggregations": {"buckets": {"buckets": list(buckets)}}}


def flagged_response(**counts: int) -> dict:
    """Anomaly buckets by start; keys are written with `_` for `:` and `-` in the name."""
    return {
        **COMPLETE,
        "aggregations": {
            "flagged": {
                "buckets": [
                    {"key_as_string": start, "doc_count": count}
                    for start, count in counts.items()
                ]
            }
        },
    }



THREE_LINE_BUCKETS = lines_response(
    line_bucket("2008-11-09T20:30:00", INFO=790, WARN=22),
    line_bucket("2008-11-09T20:31:00"),
    line_bucket("2008-11-09T20:32:00", INFO=5),
)
RANGE = range_response(T0, T0 + timedelta(minutes=2))


class FakeClient:
    """Range lookup, line histogram, then the anomalies search; records each request."""

    def __init__(
        self, lines: dict, flagged: dict | Exception, ranges: dict = RANGE
    ) -> None:
        self.responses = {"logs": [ranges, lines], "anomalies": [flagged]}
        self.requests: list[tuple[str, dict, bool | None]] = []

    def search(
        self, index: str, body: dict, allow_partial_search_results: bool | None = None
    ) -> dict:
        self.requests.append((index, body, allow_partial_search_results))
        response = self.responses[index].pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    @property
    def anomaly_requests(self) -> list[tuple[str, dict, bool | None]]:
        return [r for r in self.requests if r[0] == "anomalies"]


@pytest.fixture
def api() -> Iterator[tuple[TestClient, list[FakeClient]]]:
    clients: list[FakeClient] = []

    def reader(file_id, filters, interval):
        return read_histogram_with(clients[-1], file_id, filters, interval)

    app.dependency_overrides[get_histogram_reader] = lambda: reader
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, clients
    finally:
        app.dependency_overrides.pop(get_histogram_reader)


def get(api, flagged: dict | Exception, lines: dict = THREE_LINE_BUCKETS, **params):
    client, clients = api
    clients.append(FakeClient(lines, flagged))
    return client.get("/api/logs/histogram", params={"file_id": FILE_ID, **params})


# 1-2: counts per bucket, matched by start


def test_US_5_T_6_each_bucket_gets_the_flagged_count_for_its_start(api) -> None:
    response = get(
        api,
        flagged_response(**{"2008-11-09T20:30:00": 3, "2008-11-09T20:32:00": 1}),
    )

    assert response.status_code == 200
    buckets = response.json()["buckets"]
    assert [(b["start"], b["flagged"]) for b in buckets] == [
        ("2008-11-09T20:30:00", 3),
        ("2008-11-09T20:31:00", 0),
        ("2008-11-09T20:32:00", 1),
    ]


def test_US_5_T_6_a_bucket_without_flagged_blocks_gets_zero_not_a_missing_field(
    api,
) -> None:
    buckets = get(api, flagged_response()).json()["buckets"]

    assert [b["flagged"] for b in buckets] == [0, 0, 0]
    assert all(isinstance(b["flagged"], int) for b in buckets)


# 3: independent of the line filters


def test_US_5_T_6_a_bucket_with_no_lines_can_still_have_flagged_blocks(api) -> None:
    response = get(api, flagged_response(**{"2008-11-09T20:31:00": 2}))

    empty = response.json()["buckets"][1]
    assert (empty["total"], empty["levels"], empty["flagged"]) == (0, {}, 2)


def test_US_5_T_6_text_level_and_block_filters_do_not_reach_the_flagged_search(
    api,
) -> None:
    get(
        api,
        flagged_response(),
        q="timeout",
        level=["WARN", "ERROR"],
        block_id=["blk_1"],
    )

    sent = json.dumps(api[1][-1].anomaly_requests[0][1])
    for leaked in ("timeout", "WARN", "ERROR", "blk_1", "level", "block_ids", "message"):
        assert leaked not in sent


# 4: the flagged query


def test_US_5_T_6_the_flagged_query_is_scoped_and_uses_the_same_interval_and_format() -> None:
    body = build_flagged_query(FILE_ID, LogFilters(), "5m")

    assert body["size"] == 0
    assert {"term": {"file_id": FILE_ID}} in body["query"]["bool"]["filter"]
    assert {"term": {"flagged": True}} in body["query"]["bool"]["filter"]
    histogram = body["aggs"]["flagged"]["date_histogram"]
    assert histogram["field"] == "first_timestamp"
    assert histogram["fixed_interval"] == "5m"
    assert histogram["format"] == BUCKET_FORMAT
    assert not any("range" in clause for clause in body["query"]["bool"]["filter"])


def test_US_5_T_6_start_and_end_bound_the_first_timestamp() -> None:
    start, end = T0, T0 + timedelta(hours=1)

    body = build_flagged_query(FILE_ID, LogFilters(start=start, end=end), "1m")

    assert {
        "range": {
            "first_timestamp": {"gte": start.isoformat(), "lte": end.isoformat()}
        }
    } in body["query"]["bool"]["filter"]


def test_US_5_T_6_the_chosen_interval_reaches_the_flagged_search(api) -> None:
    get(api, flagged_response(), interval="5m")

    body = api[1][-1].anomaly_requests[0][1]
    assert body["aggs"]["flagged"]["date_histogram"]["fixed_interval"] == "5m"


def test_US_5_T_6_parse_flagged_maps_bucket_start_to_count() -> None:
    response = flagged_response(**{"2008-11-09T20:30:00": 3, "2008-11-09T20:35:00": 7})

    assert parse_flagged(response) == {
        "2008-11-09T20:30:00": 3,
        "2008-11-09T20:35:00": 7,
    }


# 5-6: never more buckets than the lines have


def test_US_5_T_6_flagged_blocks_outside_the_returned_buckets_add_nothing(api) -> None:
    response = get(
        api,
        flagged_response(**{"2008-11-09T20:30:00": 1, "2008-11-09T23:00:00": 9}),
    )

    buckets = response.json()["buckets"]
    assert [b["start"] for b in buckets] == [
        "2008-11-09T20:30:00",
        "2008-11-09T20:31:00",
        "2008-11-09T20:32:00",
    ]
    assert [b["flagged"] for b in buckets] == [1, 0, 0]


def test_US_5_T_6_no_matching_lines_means_no_buckets_and_no_anomaly_search(api) -> None:
    client, clients = api
    clients.append(
        FakeClient(lines_response(), flagged_response(), ranges=range_response(None, None))
    )

    response = client.get("/api/logs/histogram", params={"file_id": FILE_ID})

    assert response.json()["buckets"] == []
    assert clients[-1].anomaly_requests == []


def test_US_5_T_6_a_line_histogram_with_no_buckets_skips_the_anomaly_search(api) -> None:
    response = get(api, flagged_response(**{"2008-11-09T20:30:00": 4}), lines=lines_response())

    assert response.json()["buckets"] == []
    assert api[1][-1].anomaly_requests == []


# 7: missing anomalies index


def test_US_5_T_6_a_missing_anomalies_index_gives_zero_in_every_bucket(api) -> None:
    missing = NotFoundError(404, "index_not_found_exception", {})

    response = get(api, missing)

    assert response.status_code == 200
    assert [b["flagged"] for b in response.json()["buckets"]] == [0, 0, 0]


# 8: failures are errors


@pytest.mark.parametrize("problem", [TIMED_OUT, FAILED_SHARD])
def test_US_5_T_6_an_incomplete_anomalies_result_is_a_500(api, problem: dict) -> None:
    response = get(api, {**flagged_response(), **problem})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


@pytest.mark.parametrize(
    "error",
    [
        SearchConnectionError("N/A", "down", Exception("down")),
        NotFoundError(404, "something_else_exception", {}),
    ],
)
def test_US_5_T_6_an_anomalies_search_error_is_a_500_with_no_histogram(
    api, error: Exception
) -> None:
    response = get(api, error)

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


def test_US_5_T_6_the_anomalies_search_disallows_partial_results(api) -> None:
    get(api, flagged_response())

    assert api[1][-1].anomaly_requests[0][2] is False


# 9: everything else is unchanged


def test_US_5_T_6_the_line_fields_and_interval_are_unchanged(api) -> None:
    body = get(api, flagged_response(**{"2008-11-09T20:30:00": 3})).json()

    assert body["interval"] == "1m"
    assert body["buckets"][0] == {
        "start": "2008-11-09T20:30:00",
        "total": 812,
        "levels": {"INFO": 790, "WARN": 22},
        "flagged": 3,
    }
    assert [set(b) for b in body["buckets"]] == [{"start", "total", "levels", "flagged"}] * 3
    logs_requests = [r for r in api[1][-1].requests if r[0] == "logs"]
    assert len(logs_requests) == 2  # the range lookup and the line histogram, as before


def test_US_5_T_6_a_bad_interval_is_still_a_400_before_any_search(api) -> None:
    response = get(api, flagged_response(), interval="2m")

    assert response.status_code == 400
    assert api[1][-1].requests == []
