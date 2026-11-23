"""US-5-T-5: offline contract tests for the timeline histogram endpoint."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.histogram import get_histogram_reader
from app.main import app
from app.search.histogram import (
    BUCKET_FORMAT,
    Histogram,
    build_flagged_query,
    build_histogram_query,
    choose_interval,
)
from app.search.queries import LogFilters, build_logs_query

FILE_ID = "timeline-file"
START = datetime(2008, 11, 9, 20, 30, tzinfo=UTC)


@pytest.fixture
def api() -> Iterator[tuple[TestClient, list[tuple[str, LogFilters, str | None]]]]:
    """Run the real endpoint with a fake reader and record every reader call."""
    calls: list[tuple[str, LogFilters, str | None]] = []

    def reader(file_id: str, filters: LogFilters, interval: str | None) -> Histogram:
        calls.append((file_id, filters, interval))
        if file_id == "unknown-file":
            return Histogram(interval=interval or "1m")
        return Histogram(
            interval=interval or "15m",
            buckets=[
                {
                    "start": "2008-11-09T20:30:00",
                    "total": 812,
                    "levels": {"INFO": 790, "WARN": 22},
                    "flagged": 3,
                },
                {
                    "start": "2008-11-09T20:45:00",
                    "total": 0,
                    "levels": {},
                    "flagged": 1,
                },
            ],
        )

    app.dependency_overrides[get_histogram_reader] = lambda: reader
    try:
        with TestClient(app) as client:
            yield client, calls
    finally:
        app.dependency_overrides.pop(get_histogram_reader)


@pytest.mark.parametrize(
    ("span", "expected"),
    [
        (timedelta(hours=2), "1m"),
        (timedelta(hours=39), "15m"),
        (timedelta(days=30), "6h"),
        (timedelta(days=60), "1d"),
    ],
)
def test_US_5_T_5_interval_choice_stays_within_200_buckets(
    span: timedelta, expected: str
) -> None:
    assert choose_interval(START, START + span) == expected


def test_US_5_T_5_line_query_keeps_filters_and_level_subaggregation() -> None:
    filters = LogFilters(
        q=" exception ",
        level=("WARN", "ERROR"),
        start=START,
        end=START + timedelta(hours=1),
        block_ids=("blk_-42", "blk_7"),
    )

    query = build_histogram_query(FILE_ID, filters, "15m")
    logs_bool = build_logs_query(FILE_ID, filters)["query"]["bool"]

    assert query["query"]["bool"].get("must") == logs_bool.get("must")
    assert query["query"]["bool"]["filter"] == [
        *logs_bool["filter"],
        {"exists": {"field": "timestamp"}},
    ]
    assert query["size"] == 0
    assert query["aggs"]["buckets"] == {
        "date_histogram": {
            "field": "timestamp",
            "fixed_interval": "15m",
            "min_doc_count": 0,
            "format": BUCKET_FORMAT,
        },
        "aggs": {"levels": {"terms": {"field": "level", "size": 100}}},
    }


def test_US_5_T_5_flagged_query_uses_only_file_time_and_interval() -> None:
    filters = LogFilters(
        q="timeout",
        level=("WARN",),
        start=START,
        end=START + timedelta(hours=1),
        block_ids=("blk_7",),
    )

    query = build_flagged_query(FILE_ID, filters, "5m")

    assert query == {
        "query": {
            "bool": {
                "filter": [
                    {"term": {"file_id": FILE_ID}},
                    {"term": {"flagged": True}},
                    {
                        "range": {
                            "first_timestamp": {
                                "gte": START.isoformat(),
                                "lte": (START + timedelta(hours=1)).isoformat(),
                            }
                        }
                    },
                ]
            }
        },
        "size": 0,
        "aggs": {
            "flagged": {
                "date_histogram": {
                    "field": "first_timestamp",
                    "fixed_interval": "5m",
                    "min_doc_count": 1,
                    "format": BUCKET_FORMAT,
                }
            }
        },
    }


def test_US_5_T_5_endpoint_forwards_filters_and_returns_exact_shape(api) -> None:
    client, calls = api

    response = client.get(
        "/api/logs/histogram",
        params={
            "file_id": FILE_ID,
            "interval": "15m",
            "q": " exception ",
            "level": ["WARN", "ERROR"],
            "start": "2008-11-09T20:30:00Z",
            "end": "2008-11-09T21:30:00Z",
            "block_id": ["blk_-42", "blk_7"],
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "interval": "15m",
        "buckets": [
            {
                "start": "2008-11-09T20:30:00",
                "total": 812,
                "levels": {"INFO": 790, "WARN": 22},
                "flagged": 3,
            },
            {
                "start": "2008-11-09T20:45:00",
                "total": 0,
                "levels": {},
                "flagged": 1,
            },
        ],
    }
    assert calls == [
        (
            FILE_ID,
            LogFilters(
                q=" exception ",
                level=("WARN", "ERROR"),
                start=START,
                end=START + timedelta(hours=1),
                block_ids=("blk_-42", "blk_7"),
            ),
            "15m",
        )
    ]


def test_US_5_T_5_unknown_file_returns_empty_buckets_from_fake_reader(api) -> None:
    client, calls = api

    response = client.get(
        "/api/logs/histogram",
        params={"file_id": "unknown-file", "interval": "6h"},
    )

    assert response.status_code == 200
    assert response.json() == {"interval": "6h", "buckets": []}
    assert calls == [("unknown-file", LogFilters(), "6h")]


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        (
            [("file_id", FILE_ID), ("interval", "2m")],
            "interval must be one of 1m, 5m, 15m, 1h, 6h, 1d.",
        ),
        (
            [("file_id", FILE_ID), ("start", "yesterday")],
            "start must be an ISO 8601 date-time.",
        ),
        (
            [("file_id", FILE_ID), ("end", "tomorrow")],
            "end must be an ISO 8601 date-time.",
        ),
        (
            [("file_id", FILE_ID), ("block_id", "block-7")],
            "block_id must be an HDFS block or BGL node ID.",
        ),
        (
            [("file_id", FILE_ID)]
            + [("block_id", f"blk_{number}") for number in range(201)],
            "At most 200 block IDs are allowed.",
        ),
    ],
)
def test_US_5_T_5_400_messages_do_not_call_the_reader(
    api, params: list[tuple[str, str]], detail: str
) -> None:
    client, calls = api

    response = client.get("/api/logs/histogram", params=params)

    assert response.status_code == 400
    assert response.json() == {"detail": detail}
    assert calls == []
