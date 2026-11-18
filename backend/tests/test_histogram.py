"""US-5-T-1: GET /api/logs/histogram, one test or more per acceptance criterion.

OpenSearch is replaced by a fake client that returns canned aggregation
responses, so these run in CI without a search service.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from opensearchpy import NotFoundError

from app.api.histogram import get_histogram_reader
from app.main import app
from app.search import histogram as histogram_module
from app.search.histogram import (
    build_histogram_query,
    build_range_query,
    choose_interval,
    parse_histogram,
    read_histogram,
    read_histogram_with,
)
from app.search.queries import LogFilters, build_logs_query

FILE_ID = "file-a"
T0 = datetime(2008, 11, 9, 20, 30, tzinfo=UTC)


def epoch_ms(moment: datetime) -> float:
    return moment.timestamp() * 1000


def range_response(first: datetime | None, last: datetime | None) -> dict:
    value = lambda moment: None if moment is None else epoch_ms(moment)  # noqa: E731
    return {
        "hits": {"total": {"value": 0}, "hits": []},
        "aggregations": {
            "first": {"value": value(first)},
            "last": {"value": value(last)},
        },
    }


def bucket(start: str, **levels: int) -> dict:
    return {
        "key_as_string": start,
        "doc_count": sum(levels.values()),
        "levels": {"buckets": [{"key": k, "doc_count": v} for k, v in levels.items()]},
    }


def histogram_response(*buckets: dict) -> dict:
    return {"aggregations": {"buckets": {"buckets": list(buckets)}}}


class FakeClient:
    """Answers the range lookup, then the histogram; records every request body."""

    def __init__(self, *responses: dict) -> None:
        self.responses = list(responses)
        self.bodies: list[dict] = []

    def search(self, index: str, body: dict) -> dict:
        self.bodies.append(body)
        return self.responses.pop(0)


THREE_BUCKETS = histogram_response(
    bucket("2008-11-09T20:30:00", INFO=790, WARN=22),
    bucket("2008-11-09T20:31:00"),
    bucket("2008-11-09T20:32:00", INFO=5),
)


@pytest.fixture
def api() -> Iterator[tuple[TestClient, list[FakeClient]]]:
    """The real endpoint and reader, with OpenSearch replaced by a FakeClient."""
    clients: list[FakeClient] = []

    def reader(file_id, filters, interval):
        return read_histogram_with(clients[-1], file_id, filters, interval)

    app.dependency_overrides[get_histogram_reader] = lambda: reader
    try:
        with TestClient(app) as client:
            yield client, clients
    finally:
        app.dependency_overrides.pop(get_histogram_reader)


# 1. 200 with an interval and buckets sorted by start; total = sum of levels


def test_US_5_T_1_returns_interval_and_buckets_in_order(api) -> None:
    client, clients = api
    clients.append(
        FakeClient(range_response(T0, T0 + timedelta(minutes=2)), THREE_BUCKETS)
    )

    response = client.get("/api/logs/histogram", params={"file_id": FILE_ID})

    assert response.status_code == 200
    body = response.json()
    assert body["interval"] == "1m"
    starts = [b["start"] for b in body["buckets"]]
    assert starts == [
        "2008-11-09T20:30:00",
        "2008-11-09T20:31:00",
        "2008-11-09T20:32:00",
    ]
    assert starts == sorted(starts)
    assert body["buckets"][0] == {
        "start": "2008-11-09T20:30:00",
        "total": 812,
        "levels": {"INFO": 790, "WARN": 22},
    }


def test_US_5_T_1_each_bucket_total_is_the_sum_of_its_levels(api) -> None:
    client, clients = api
    clients.append(
        FakeClient(range_response(T0, T0 + timedelta(minutes=2)), THREE_BUCKETS)
    )

    buckets = client.get("/api/logs/histogram", params={"file_id": FILE_ID}).json()[
        "buckets"
    ]

    assert all(b["total"] == sum(b["levels"].values()) for b in buckets)


def test_US_5_T_1_buckets_are_utc_aligned_and_formatted_like_timestamps() -> None:
    aggregation = build_histogram_query(FILE_ID, LogFilters(), "15m")["aggs"]["buckets"]

    assert aggregation["date_histogram"]["fixed_interval"] == "15m"
    assert aggregation["date_histogram"]["format"] == "yyyy-MM-dd'T'HH:mm:ss"
    assert (
        "time_zone" not in aggregation["date_histogram"]
    )  # OpenSearch's default is UTC
    assert aggregation["aggs"]["levels"]["terms"]["field"] == "level"


# 2. empty buckets between the first and last line are returned with total 0


def test_US_5_T_1_empty_buckets_have_total_zero_and_no_levels(api) -> None:
    client, clients = api
    clients.append(
        FakeClient(range_response(T0, T0 + timedelta(minutes=2)), THREE_BUCKETS)
    )

    middle = client.get("/api/logs/histogram", params={"file_id": FILE_ID}).json()[
        "buckets"
    ][1]

    assert middle == {"start": "2008-11-09T20:31:00", "total": 0, "levels": {}}


def test_US_5_T_1_query_keeps_empty_buckets() -> None:
    query = build_histogram_query(FILE_ID, LogFilters(), "1m")

    assert query["aggs"]["buckets"]["date_histogram"]["min_doc_count"] == 0
    assert query["size"] == 0


# 3. same filters as /api/logs, and only lines with a timestamp are counted

ALL_FILTERS = LogFilters(
    q=" exception ",
    level=("WARN", "ERROR"),
    start=datetime(2008, 11, 9, 20, 0, tzinfo=UTC),
    end=datetime(2008, 11, 9, 21, 0, tzinfo=UTC),
    block_ids=("blk_-42", "blk_7"),
)


@pytest.mark.parametrize(
    "filters",
    [
        LogFilters(),
        ALL_FILTERS,
        LogFilters(level=("INFO",)),
        LogFilters(block_ids=("blk_1",)),
    ],
)
def test_US_5_T_1_filters_exactly_like_the_logs_endpoint(filters: LogFilters) -> None:
    logs_bool = build_logs_query(FILE_ID, filters)["query"]["bool"]

    for query in (
        build_histogram_query(FILE_ID, filters, "1m"),
        build_range_query(FILE_ID, filters),
    ):
        histogram_bool = query["query"]["bool"]
        assert histogram_bool.get("must") == logs_bool.get("must")
        assert histogram_bool["filter"] == [
            *logs_bool["filter"],
            {"exists": {"field": "timestamp"}},
        ]


def test_US_5_T_1_counts_only_lines_with_a_timestamp() -> None:
    filters = build_histogram_query(FILE_ID, LogFilters(), "1m")["query"]["bool"][
        "filter"
    ]

    assert {"exists": {"field": "timestamp"}} in filters


def test_US_5_T_1_endpoint_passes_every_filter_to_the_search(api) -> None:
    client, clients = api
    clients.append(FakeClient(range_response(T0, T0), THREE_BUCKETS))

    response = client.get(
        "/api/logs/histogram",
        params={
            "file_id": FILE_ID,
            "q": " exception ",
            "level": ["WARN", "ERROR"],
            "start": "2008-11-09T20:00:00",
            "end": "2008-11-09T21:00:00",
            "block_id": ["blk_-42", "blk_7"],
        },
    )

    assert response.status_code == 200
    expected = build_histogram_query(FILE_ID, ALL_FILTERS, "1m")["query"]
    assert clients[-1].bodies[1]["query"] == expected


def test_US_5_T_1_building_a_query_does_not_change_the_logs_query() -> None:
    before = build_logs_query(FILE_ID, ALL_FILTERS)
    build_histogram_query(FILE_ID, ALL_FILTERS, "1m")

    assert build_logs_query(FILE_ID, ALL_FILTERS) == before
    assert {"exists": {"field": "timestamp"}} not in before["query"]["bool"]["filter"]


# 4. without interval, the smallest interval giving at most 200 buckets


@pytest.mark.parametrize(
    ("span", "expected"),
    [
        (timedelta(hours=2), "1m"),
        (timedelta(hours=39), "15m"),
        (timedelta(days=30), "6h"),
        (timedelta(days=60), "1d"),
        (timedelta(days=400), "1d"),
        (timedelta(0), "1m"),
    ],
)
def test_US_5_T_1_chooses_the_smallest_interval_with_at_most_200_buckets(
    span: timedelta, expected: str
) -> None:
    first = datetime(2008, 11, 9, 0, 0, tzinfo=UTC)

    assert choose_interval(first, first + span) == expected


def test_US_5_T_1_counts_buckets_on_utc_boundaries() -> None:
    first = datetime(2008, 11, 9, 0, 0, 30, tzinfo=UTC)

    # Minutes 0..199 are exactly 200 one-minute buckets; one more needs 5m.
    assert choose_interval(first, first.replace(hour=3, minute=19)) == "1m"
    assert choose_interval(first, first.replace(hour=3, minute=20)) == "5m"


def test_US_5_T_1_endpoint_uses_the_chosen_interval(api) -> None:
    client, clients = api
    clients.append(
        FakeClient(range_response(T0, T0 + timedelta(hours=39)), THREE_BUCKETS)
    )

    body = client.get("/api/logs/histogram", params={"file_id": FILE_ID}).json()

    assert body["interval"] == "15m"
    assert (
        clients[-1].bodies[1]["aggs"]["buckets"]["date_histogram"]["fixed_interval"]
        == "15m"
    )


# 5. a requested interval overrides the automatic choice


def test_US_5_T_1_requested_interval_is_used(api) -> None:
    client, clients = api
    clients.append(
        FakeClient(range_response(T0, T0 + timedelta(minutes=2)), THREE_BUCKETS)
    )

    body = client.get(
        "/api/logs/histogram", params={"file_id": FILE_ID, "interval": "1h"}
    ).json()

    assert body["interval"] == "1h"
    assert (
        clients[-1].bodies[1]["aggs"]["buckets"]["date_histogram"]["fixed_interval"]
        == "1h"
    )


# 6. an unknown interval is rejected


@pytest.mark.parametrize("interval", ["2m", "1H", "", "60s", "1w"])
def test_US_5_T_1_rejects_an_unknown_interval(api, interval: str) -> None:
    client, clients = api

    response = client.get(
        "/api/logs/histogram", params={"file_id": FILE_ID, "interval": interval}
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "interval must be one of 1m, 5m, 15m, 1h, 6h, 1d."
    }
    assert clients == []  # rejected before any search


# 7. a start (or end) that isn't an ISO 8601 date-time is rejected


@pytest.mark.parametrize("name", ["start", "end"])
def test_US_5_T_1_rejects_a_bad_time_bound(api, name: str) -> None:
    client, _ = api

    response = client.get(
        "/api/logs/histogram", params={"file_id": FILE_ID, name: "yesterday"}
    )

    assert response.status_code == 400
    assert response.json() == {"detail": f"{name} must be an ISO 8601 date-time."}


def test_US_5_T_1_rejects_a_bad_block_id_like_the_logs_endpoint(api) -> None:
    client, _ = api

    response = client.get(
        "/api/logs/histogram", params={"file_id": FILE_ID, "block_id": "block-7"}
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "block_id must look like blk_123."}


# 8. a file with no matching lines gives no buckets


def test_US_5_T_1_unknown_file_returns_no_buckets(api) -> None:
    client, clients = api
    clients.append(FakeClient(range_response(None, None)))

    response = client.get("/api/logs/histogram", params={"file_id": "nope"})

    assert response.status_code == 200
    assert response.json() == {"interval": "1m", "buckets": []}
    assert len(clients[-1].bodies) == 1  # no histogram search when nothing matches


def test_US_5_T_1_no_matches_keeps_the_requested_interval(api) -> None:
    client, clients = api
    clients.append(FakeClient(range_response(None, None)))

    body = client.get(
        "/api/logs/histogram", params={"file_id": "nope", "interval": "6h"}
    ).json()

    assert body == {"interval": "6h", "buckets": []}


def test_US_5_T_1_missing_index_returns_no_buckets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class NoIndexClient:
        closed = False

        def search(self, index: str, body: dict) -> dict:
            raise NotFoundError(404, "index_not_found_exception", {})

        def close(self) -> None:
            NoIndexClient.closed = True

    monkeypatch.setattr(histogram_module, "get_client", NoIndexClient)

    result = read_histogram("nope")

    assert (result.interval, result.buckets) == ("1m", [])
    assert NoIndexClient.closed


def test_US_5_T_1_parse_keeps_bucket_order() -> None:
    result = parse_histogram(THREE_BUCKETS, "1m")

    assert [b["start"] for b in result.buckets] == [
        "2008-11-09T20:30:00",
        "2008-11-09T20:31:00",
        "2008-11-09T20:32:00",
    ]
