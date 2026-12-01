"""HTTP contract tests for log uploads with indexing replaced by a fake."""

from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError

from app.anomaly import AnomalyModelUnavailableError, BlockScore, score_blocks
from app.api import upload
from app.api.upload import get_anomaly_indexer, get_block_scorer, get_line_indexer
from app.main import app

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "hdfs_mixed.log"
BGL_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "bgl_mixed.log"


class FlagsE11:
    """Fake model: a block is unusual if it contains event E11."""

    name = "fake-model"

    def score(self, sequences: Sequence[Sequence[str]]) -> list[BlockScore]:
        return [BlockScore(float("E11" in s), "E11" in s) for s in sequences]


@pytest.fixture
def scorer() -> Mock:
    return Mock(side_effect=lambda _log_format, lines: score_blocks(lines, FlagsE11()))


@pytest.fixture
def anomaly_indexer() -> Mock:
    return Mock(side_effect=lambda _file_id, blocks: len(blocks))


@pytest.fixture
def api(scorer: Mock, anomaly_indexer: Mock) -> Iterator[tuple[TestClient, Mock]]:
    indexer = Mock(side_effect=lambda _file_id, lines: len(lines))
    app.dependency_overrides[get_line_indexer] = lambda: indexer
    app.dependency_overrides[get_block_scorer] = lambda: scorer
    app.dependency_overrides[get_anomaly_indexer] = lambda: anomaly_indexer
    try:
        with TestClient(app) as client:
            yield client, indexer
    finally:
        for dependency in (get_line_indexer, get_block_scorer, get_anomaly_indexer):
            app.dependency_overrides.pop(dependency)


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
        "format": "hdfs",
        "lines_total": 4,
        "lines_parsed": 3,
        "lines_unparsed": 1,
        "blocks_total": 2,
        "blocks_flagged": 1,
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
        "format": "hdfs",
        "lines_total": 5,
        "lines_parsed": 3,
        "lines_unparsed": 2,
        "blocks_total": 0,
        "blocks_flagged": 0,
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


def test_US_8_T_1_AC3_upload_detects_bgl_once_and_indexes_with_one_parser(
    api: tuple[TestClient, Mock], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, indexer = api
    detector = Mock(wraps=upload.detect_format)
    monkeypatch.setattr(upload, "detect_format", detector)

    response = client.post(
        "/api/logs/upload",
        files={
            "file": (
                BGL_FIXTURE_PATH.name,
                BGL_FIXTURE_PATH.read_bytes(),
                "text/plain",
            )
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "file_id": body["file_id"],
        "filename": "bgl_mixed.log",
        "format": "bgl",
        "lines_total": 5,
        "lines_parsed": 3,
        "lines_unparsed": 2,
        "blocks_total": 3,
        "blocks_flagged": 0,
    }
    detector.assert_called_once()
    indexed_lines = indexer.call_args.args[1]
    assert [line.parsed for line in indexed_lines] == [
        True,
        True,
        False,
        False,
        True,
    ]
    assert [line.event_id for line in indexed_lines] == [
        "B77",
        None,
        None,
        None,
        None,
    ]
    assert [line.block_ids for line in indexed_lines] == [
        ["bgl_node_R02-M1-N0-C:J12-U11"],
        ["bgl_node_R04-M1-N4-I:J18-U11"],
        [],
        [],
        ["bgl_node_R11-M0-NC-I:J18-U01"],
    ]


def test_US_8_T_1_AC3_unknown_upload_keeps_even_valid_later_lines_unparsed(
    api: tuple[TestClient, Mock],
) -> None:
    client, indexer = api
    content = "".join(f"unknown line {number}\n" for number in range(20))
    content += "081109 203615 148 INFO dfs.DataNode: Receiving block blk_42\n"

    response = client.post(
        "/api/logs/upload",
        files={"file": ("unknown.log", content.encode(), "text/plain")},
    )

    assert response.status_code == 201
    assert response.json()["format"] == "unknown"
    assert response.json()["lines_parsed"] == 0
    assert response.json()["lines_unparsed"] == 21
    assert all(not line.parsed for line in indexer.call_args.args[1])


def test_US_8_T_2_AC6_upload_indexes_bgl_event_ids_in_physical_line_order(
    api: tuple[TestClient, Mock],
) -> None:
    client, indexer = api
    prefix = (
        "1117838570 2005.06.03 R02-M1-N0-C:J12-U11 "
        "2005-06-03-15.42.50.675872 R02-M1-N0-C:J12-U11 RAS KERNEL INFO "
    )
    messages = [
        "instruction cache parity error corrected",
        "rts internal error",
        "unknown diagnostic",
    ]
    content = "\n".join(
        [
            prefix + messages[0],
            "unparsed",
            "APPREAD " + prefix + messages[1],
            prefix + messages[2],
        ]
    )

    response = client.post(
        "/api/logs/upload",
        files={"file": ("bgl.log", content.encode(), "text/plain")},
    )

    assert response.status_code == 201
    assert response.json()["format"] == "bgl"
    assert response.json()["lines_parsed"] == 3
    file_id, lines = indexer.call_args.args
    assert file_id == response.json()["file_id"]
    assert [line.line_no for line in lines] == [1, 2, 3, 4]
    assert [line.event_id for line in lines] == ["B77", None, "B107", None]
    assert [line.message for line in lines] == [messages[0], None, messages[1], messages[2]]
    assert [line.raw for line in lines] == content.splitlines()


def test_US_8_T_1_AC4_hdfs_upload_reports_format_without_changing_lines(
    api: tuple[TestClient, Mock],
) -> None:
    client, indexer = api

    response = client.post(
        "/api/logs/upload",
        files={
            "file": (FIXTURE_PATH.name, FIXTURE_PATH.read_bytes(), "text/plain")
        },
    )

    assert response.status_code == 201
    assert response.json()["format"] == "hdfs"
    assert [line.event_id for line in indexer.call_args.args[1]] == [
        "E11",
        "E21",
        None,
        None,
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


def test_blocks_are_scored_and_stored_under_the_upload_file_id(
    api: tuple[TestClient, Mock], anomaly_indexer: Mock
) -> None:
    client, _indexer = api

    response = client.post(
        "/api/logs/upload",
        files={"file": (FIXTURE_PATH.name, FIXTURE_PATH.read_bytes(), "text/plain")},
    )

    assert response.status_code == 201
    anomaly_indexer.assert_called_once()
    stored_file_id, blocks = anomaly_indexer.call_args.args
    assert stored_file_id == response.json()["file_id"]
    assert [
        (b.block_id, b.score, b.flagged, b.first_line, b.last_line, b.line_count, b.model)
        for b in blocks
    ] == [
        ("blk_38865049064139660", 1.0, True, 1, 1, 1, "fake-model"),
        ("blk_-42", 0.0, False, 2, 2, 1, "fake-model"),
    ]


def test_unavailable_model_fails_the_upload_before_anything_is_written(
    api: tuple[TestClient, Mock], scorer: Mock, anomaly_indexer: Mock
) -> None:
    client, indexer = api
    scorer.side_effect = AnomalyModelUnavailableError("no model file")

    response = client.post(
        "/api/logs/upload",
        files={"file": (FIXTURE_PATH.name, FIXTURE_PATH.read_bytes(), "text/plain")},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "The anomaly model is not available."}
    indexer.assert_not_called()
    anomaly_indexer.assert_not_called()


def test_bad_upload_is_still_a_400_when_the_model_is_unavailable(
    api: tuple[TestClient, Mock], scorer: Mock
) -> None:
    client, _indexer = api
    scorer.side_effect = AnomalyModelUnavailableError("no model file")

    response = client.post(
        "/api/logs/upload", files={"file": ("logs.csv", b"content", "text/plain")}
    )

    assert response.status_code == 400
    scorer.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [ConnectionError("N/A", "unavailable"), RuntimeError("incomplete indexing")],
)
def test_anomaly_storage_errors_use_fastapi_default_shape(
    api: tuple[TestClient, Mock], anomaly_indexer: Mock, error: Exception
) -> None:
    client, indexer = api
    anomaly_indexer.side_effect = error

    response = client.post(
        "/api/logs/upload",
        files={"file": ("sample.log", b"content", "text/plain")},
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    indexer.assert_called_once()


def test_real_scorer_reports_a_missing_model_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Without overriding the scorer, a missing MODEL_PATH gives the 500 above."""
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "missing.json"))
    indexer = Mock(side_effect=lambda _file_id, lines: len(lines))
    app.dependency_overrides[get_line_indexer] = lambda: indexer
    app.dependency_overrides[get_anomaly_indexer] = lambda: Mock()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/logs/upload",
                files={"file": ("sample.log", b"content", "text/plain")},
            )
    finally:
        app.dependency_overrides.pop(get_line_indexer)
        app.dependency_overrides.pop(get_anomaly_indexer)

    assert response.status_code == 500
    assert response.json() == {"detail": "The anomaly model is not available."}
    indexer.assert_not_called()
