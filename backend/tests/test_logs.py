"""HTTP contract tests with retrieval replaced through FastAPI's dependency."""

from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError

from app.api.logs import get_log_reader
from app.main import app
from app.models import LogLine
from app.parsing import parse_line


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
        **parse_line(
            "081109 203615 148 INFO dfs.DataNode: Receiving blk_-42\n", 1
        ).model_dump(),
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
            }
        ],
    }
    reader.assert_called_once_with("file-a", 1, 50)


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
    reader.assert_called_once_with("file-a", page, page_size)


def test_unparsed_line_keeps_raw_and_nulls(api: tuple[TestClient, Mock]) -> None:
    client, reader = api
    line = LogLine(file_id="file-a", **parse_line("malformed\r\n", 9).model_dump())
    reader.return_value = (1, [line])

    response = client.get("/api/logs", params={"file_id": "file-a"})

    assert response.status_code == 200
    assert response.json()["items"] == [line.model_dump(mode="json")]


def test_unknown_file_returns_empty_page(api: tuple[TestClient, Mock]) -> None:
    client, reader = api

    response = client.get("/api/logs", params={"file_id": "unknown"})

    assert response.status_code == 200
    assert response.json() == {"total": 0, "page": 1, "page_size": 50, "items": []}
    reader.assert_called_once_with("unknown", 1, 50)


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
