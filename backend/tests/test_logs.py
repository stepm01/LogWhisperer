"""HTTP contract tests with retrieval replaced through FastAPI's dependency."""

from collections.abc import Iterator
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError

from app.api.logs import get_log_reader
from app.main import app
from app.models import LogLine
from app.search.queries import LogFilters


@pytest.fixture
def api() -> Iterator[tuple[TestClient, Mock]]:
    reader = Mock(return_value=(0, []))
    app.dependency_overrides[get_log_reader] = lambda: reader
    try:
        with TestClient(app) as client:
            yield client, reader
    finally:
        app.dependency_overrides.pop(get_log_reader)


def test_defaults_and_complete_response_shape(api: tuple[TestClient, Mock]) -> None:
    client, reader = api
    line = LogLine(
        file_id="file-a",
        line_no=1,
        timestamp=datetime(2008, 11, 9, 20, 36, 15),
        pid=148,
        level="INFO",
        component="dfs.DataNode",
        message="Receiving blk_-42",
        raw="081109 203615 148 INFO dfs.DataNode: Receiving blk_-42\n",
        parsed=True,
        block_ids=["blk_-42"],
        event_id="E5",
    )
    reader.return_value = (123, [line])

    response = client.get("/api/logs", params={"file_id": "file-a"})

    assert response.status_code == 200
    assert response.json() == {
        "total": 123,
        "page": 1,
        "page_size": 50,
        "items": [
            {
                "file_id": "file-a",
                "line_no": 1,
                "timestamp": "2008-11-09T20:36:15",
                "pid": 148,
                "level": "INFO",
                "component": "dfs.DataNode",
                "message": "Receiving blk_-42",
                "raw": "081109 203615 148 INFO dfs.DataNode: Receiving blk_-42\n",
                "parsed": True,
                "block_ids": ["blk_-42"],
                "event_id": "E5",
            }
        ],
    }
    reader.assert_called_once_with("file-a", 1, 50, LogFilters())


@pytest.mark.parametrize("page,page_size", [(1, 1), (2, 50), (501, 200)])
def test_custom_paging_parameters(
    api: tuple[TestClient, Mock], page: int, page_size: int
) -> None:
    client, reader = api

    response = client.get(
        "/api/logs",
        params={
            "file_id": "file-a",
            "page": page,
            "page_size": page_size,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "total": 0,
        "page": page,
        "page_size": page_size,
        "items": [],
    }
    reader.assert_called_once_with("file-a", page, page_size, LogFilters())


def test_unparsed_line_keeps_raw_and_nulls(api: tuple[TestClient, Mock]) -> None:
    client, reader = api
    line = LogLine(
        file_id="file-a",
        line_no=9,
        timestamp=None,
        pid=None,
        level=None,
        component=None,
        message=None,
        raw="malformed\r\n",
        parsed=False,
    )
    reader.return_value = (1, [line])

    response = client.get("/api/logs", params={"file_id": "file-a"})

    assert response.status_code == 200
    assert response.json()["items"] == [line.model_dump(mode="json")]


def test_unknown_file_returns_empty_page(api: tuple[TestClient, Mock]) -> None:
    client, reader = api

    response = client.get("/api/logs", params={"file_id": "unknown"})

    assert response.status_code == 200
    assert response.json() == {"total": 0, "page": 1, "page_size": 50, "items": []}
    reader.assert_called_once_with("unknown", 1, 50, LogFilters())


def test_combined_filters_reach_reader_with_repeatable_levels_and_utc_dates(
    api: tuple[TestClient, Mock],
) -> None:
    client, reader = api
    reader.return_value = (3, [])

    response = client.get(
        "/api/logs",
        params=[
            ("file_id", "file-a"),
            ("q", "timeout"),
            ("level", "WARN"),
            ("level", "ERROR"),
            ("start", "2008-11-09T21:36:00+01:00"),
            ("end", "2008-11-09T20:37:00Z"),
        ],
    )

    assert response.status_code == 200
    assert response.json() == {"total": 3, "page": 1, "page_size": 50, "items": []}
    reader.assert_called_once_with(
        "file-a",
        1,
        50,
        LogFilters(
            q="timeout",
            level=("WARN", "ERROR"),
            start=datetime(2008, 11, 9, 20, 36, tzinfo=UTC),
            end=datetime(2008, 11, 9, 20, 37, tzinfo=UTC),
        ),
    )


@pytest.mark.parametrize(
    "name,value,expected",
    [
        ("q", "Receiving", LogFilters(q="Receiving")),
        ("level", "INFO", LogFilters(level=("INFO",))),
        (
            "start",
            "2008-11-09T20:36",
            LogFilters(start=datetime(2008, 11, 9, 20, 36, tzinfo=UTC)),
        ),
        (
            "end",
            "2008-11-09T20:37:00",
            LogFilters(end=datetime(2008, 11, 9, 20, 37, tzinfo=UTC)),
        ),
        (
            "block_id",
            "blk_-1608999687919862906",
            LogFilters(block_ids=("blk_-1608999687919862906",)),
        ),
    ],
)
def test_each_filter_is_optional(
    api: tuple[TestClient, Mock], name: str, value: str, expected: LogFilters
) -> None:
    client, reader = api

    response = client.get("/api/logs", params={"file_id": "file-a", name: value})

    assert response.status_code == 200
    reader.assert_called_once_with("file-a", 1, 50, expected)


@pytest.mark.parametrize(
    "name,value",
    [
        ("start", "invalid"),
        ("end", "invalid"),
        ("start", "2008-11-09"),
        ("end", "2008-02-30T20:37:00"),
        ("start", ""),
        ("end", "1234567890"),
        ("start", "2008-11-09T20:36:00+01:70"),
    ],
)
def test_invalid_dates_return_exact_400_before_retrieving(
    api: tuple[TestClient, Mock], name: str, value: str
) -> None:
    client, reader = api

    response = client.get("/api/logs", params={"file_id": "unknown", name: value})

    assert response.status_code == 400
    assert response.json() == {"detail": f"{name} must be an ISO 8601 date-time."}
    reader.assert_not_called()


def test_repeated_block_ids_combine_with_other_filters(
    api: tuple[TestClient, Mock],
) -> None:
    client, reader = api

    response = client.get(
        "/api/logs",
        params=[
            ("file_id", "file-a"),
            ("level", "WARN"),
            ("block_id", "blk_38865049064139660"),
            ("block_id", "blk_-1608999687919862906"),
        ],
    )

    assert response.status_code == 200
    reader.assert_called_once_with(
        "file-a",
        1,
        50,
        LogFilters(
            level=("WARN",),
            block_ids=("blk_38865049064139660", "blk_-1608999687919862906"),
        ),
    )


def test_two_hundred_block_ids_are_allowed(api: tuple[TestClient, Mock]) -> None:
    client, reader = api
    ids = [f"blk_{n}" for n in range(200)]

    response = client.get(
        "/api/logs", params=[("file_id", "file-a")] + [("block_id", i) for i in ids]
    )

    assert response.status_code == 200
    reader.assert_called_once_with("file-a", 1, 50, LogFilters(block_ids=tuple(ids)))


def test_more_than_two_hundred_block_ids_return_exact_400(
    api: tuple[TestClient, Mock],
) -> None:
    client, reader = api
    params = [("file_id", "file-a")] + [("block_id", f"blk_{n}") for n in range(201)]

    response = client.get("/api/logs", params=params)

    assert response.status_code == 400
    assert response.json() == {"detail": "At most 200 block IDs are allowed."}
    reader.assert_not_called()


@pytest.mark.parametrize(
    "value", ["", "blk_", "blk_12a", "BLK_123", "123", "blk_1 ", "blk_1,blk_2"]
)
def test_malformed_block_id_returns_exact_400(
    api: tuple[TestClient, Mock], value: str
) -> None:
    client, reader = api

    response = client.get(
        "/api/logs",
        params=[("file_id", "file-a"), ("block_id", "blk_1"), ("block_id", value)],
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "block_id must be an HDFS block or BGL node ID."
    }
    reader.assert_not_called()


def test_US_8_T_1_AC5_logs_accepts_bgl_node_id(api: tuple[TestClient, Mock]) -> None:
    client, reader = api
    block_id = "bgl_node_R02-M1-N0-C:J12-U11"

    response = client.get(
        "/api/logs", params={"file_id": "file-a", "block_id": block_id}
    )

    assert response.status_code == 200
    reader.assert_called_once_with(
        "file-a", 1, 50, LogFilters(block_ids=(block_id,))
    )


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"file_id": "file-a", "page": 0},
        {"file_id": "file-a", "page": -1},
        {"file_id": "file-a", "page": "invalid"},
        {"file_id": "file-a", "page_size": 0},
        {"file_id": "file-a", "page_size": 201},
        {"file_id": "file-a", "page_size": "invalid"},
    ],
)
def test_invalid_parameters_fail_before_retrieving(
    api: tuple[TestClient, Mock], params: dict[str, object]
) -> None:
    client, reader = api

    response = client.get("/api/logs", params=params)

    assert response.status_code == 422
    assert "detail" in response.json()
    reader.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        ConnectionError("N/A", "unavailable"),
        RuntimeError("incomplete results"),
    ],
)
def test_search_errors_use_fastapi_default_shape(
    api: tuple[TestClient, Mock], error: Exception
) -> None:
    client, reader = api
    reader.side_effect = error

    response = client.get("/api/logs", params={"file_id": "file-a"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
