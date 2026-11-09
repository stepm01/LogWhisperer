"""HTTP contract tests for log uploads with indexing replaced by a fake."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError

from app.api import upload
from app.api.upload import get_line_indexer
from app.main import app

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "hdfs_mixed.log"


@pytest.fixture
def api() -> Iterator[tuple[TestClient, Mock]]:
    indexer = Mock(side_effect=lambda _file_id, lines: len(lines))
    app.dependency_overrides[get_line_indexer] = lambda: indexer
    try:
        with TestClient(app) as client:
            yield client, indexer
    finally:
        app.dependency_overrides.pop(get_line_indexer)


def test_upload_parses_indexes_and_returns_statistics(
    api: tuple[TestClient, Mock],
) -> None:
    client, indexer = api
    content = FIXTURE_PATH.read_bytes()

    response = client.post(
        "/api/logs/upload",
        files={"file": (FIXTURE_PATH.name, content, "text/plain")},
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "file_id": body["file_id"],
        "filename": "hdfs_mixed.log",
        "lines_total": 4,
        "lines_parsed": 3,
        "lines_unparsed": 1,
    }
    assert UUID(body["file_id"]).version == 4
    assert UUID(body["file_id"]).hex == body["file_id"]

    indexer.assert_called_once()
    indexed_file_id, lines = indexer.call_args.args
    assert indexed_file_id == body["file_id"]
    assert [line.line_no for line in lines] == [1, 2, 3, 4]
    assert [line.raw for line in lines] == [
        "081109 203615 148 INFO dfs.DataNode$PacketResponder: "
        "PacketResponder 1 for block blk_38865049064139660 terminating",
        "081109 203616 19 WARN dfs.FSDataset: Deleting block blk_-42 file /tmp/blk_-42",
        "not an HDFS log line containing blk_123",
        "081109 203617 20 ERROR dfs.DataNode: Disk failure",
    ]
    assert [line.parsed for line in lines] == [True, True, False, True]
    assert [line.event_id for line in lines] == ["E11", "E21", None, None]
    assert [
        (line.timestamp, line.pid, line.level, line.component, line.message)
        for line in lines
    ] == [
        (
            datetime(2008, 11, 9, 20, 36, 15),
            148,
            "INFO",
            "dfs.DataNode$PacketResponder",
            "PacketResponder 1 for block blk_38865049064139660 terminating",
        ),
        (
            datetime(2008, 11, 9, 20, 36, 16),
            19,
            "WARN",
            "dfs.FSDataset",
            "Deleting block blk_-42 file /tmp/blk_-42",
        ),
        (None, None, None, None, None),
        (
            datetime(2008, 11, 9, 20, 36, 17),
            20,
            "ERROR",
            "dfs.DataNode",
            "Disk failure",
        ),
    ]
    assert [line.block_ids for line in lines] == [
        ["blk_38865049064139660"],
        ["blk_-42", "blk_-42"],
        [],
        [],
    ]


def test_invalid_utf8_is_replaced_and_every_line_is_indexed(
    api: tuple[TestClient, Mock],
) -> None:
    client, indexer = api
    content = (
        b"081109 203615 148 INFO dfs.DataNode: Before\n"
        b"081109 203616 148 WARN dfs.DataNode: Bad byte \xff\n"
        b"\n"
        b"unparseable line with bad byte \xfe\n"
        b"081109 203617 148 INFO dfs.DataNode: Caf\xc3\xa9 after"
    )

    response = client.post(
        "/api/logs/upload",
        files={"file": ("invalid-utf8.log", content, "text/plain")},
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "file_id": body["file_id"],
        "filename": "invalid-utf8.log",
        "lines_total": 5,
        "lines_parsed": 3,
        "lines_unparsed": 2,
    }
    indexer.assert_called_once()
    indexed_file_id, lines = indexer.call_args.args
    assert indexed_file_id == body["file_id"]
    assert [line.line_no for line in lines] == [1, 2, 3, 4, 5]
    assert [line.raw for line in lines] == [
        "081109 203615 148 INFO dfs.DataNode: Before",
        "081109 203616 148 WARN dfs.DataNode: Bad byte \ufffd",
        "",
        "unparseable line with bad byte \ufffd",
        "081109 203617 148 INFO dfs.DataNode: Caf\u00e9 after",
    ]
    assert [line.parsed for line in lines] == [True, True, False, False, True]
    assert [line.message for line in lines] == [
        "Before",
        "Bad byte \ufffd",
        None,
        None,
        "Caf\u00e9 after",
    ]


def test_each_upload_gets_a_new_file_id(api: tuple[TestClient, Mock]) -> None:
    client, indexer = api
    files = {"file": ("sample.txt", b"not an HDFS line", "text/plain")}

    first = client.post("/api/logs/upload", files=files)
    second = client.post("/api/logs/upload", files=files)

    assert first.status_code == second.status_code == 201
    assert first.json()["file_id"] != second.json()["file_id"]
    assert indexer.call_count == 2


def test_empty_file_is_rejected_without_indexing(api: tuple[TestClient, Mock]) -> None:
    client, indexer = api

    response = client.post(
        "/api/logs/upload",
        files={"file": ("empty.log", b"", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "File is empty."}
    indexer.assert_not_called()


@pytest.mark.parametrize("filename", ["logs.csv", "logs", "logs.log.gz"])
def test_unsupported_extension_is_rejected_without_indexing(
    api: tuple[TestClient, Mock], filename: str
) -> None:
    client, indexer = api

    response = client.post(
        "/api/logs/upload",
        files={"file": (filename, b"content", "text/plain")},
    )

    assert response.status_code == 400
    assert response.json() == {"detail": "Only .log and .txt files are supported."}
    indexer.assert_not_called()


def test_extension_check_is_case_insensitive(api: tuple[TestClient, Mock]) -> None:
    client, indexer = api

    response = client.post(
        "/api/logs/upload",
        files={"file": ("LOGS.TXT", b"content", "text/plain")},
    )

    assert response.status_code == 201
    indexer.assert_called_once()


def test_file_at_size_limit_is_allowed(
    api: tuple[TestClient, Mock], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, indexer = api
    monkeypatch.setattr(upload, "MAX_FILE_SIZE_BYTES", 7)

    response = client.post(
        "/api/logs/upload",
        files={"file": ("limit.log", b"1234567", "text/plain")},
    )

    assert response.status_code == 201
    indexer.assert_called_once()


def test_file_over_size_limit_is_rejected_without_indexing(
    api: tuple[TestClient, Mock], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, indexer = api
    monkeypatch.setattr(upload, "MAX_FILE_SIZE_BYTES", 7)

    response = client.post(
        "/api/logs/upload",
        files={"file": ("large.log", b"12345678", "text/plain")},
    )

    assert response.status_code == 413
    assert response.json() == {"detail": "File is larger than 200 MB."}
    indexer.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [ConnectionError("N/A", "unavailable"), RuntimeError("incomplete indexing")],
)
def test_indexing_errors_use_fastapi_default_shape(
    api: tuple[TestClient, Mock], error: Exception
) -> None:
    client, indexer = api
    indexer.side_effect = error

    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.log", b"content", "text/plain")},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
