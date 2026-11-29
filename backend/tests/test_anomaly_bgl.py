"""US-8-T-4: a BGL upload is scored with a BGL model, picked by the detected format.

No OpenSearch, API key or real model: the indexers are fakes and the model files
are small ones written to a temporary folder.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.anomaly import AnomalyModelUnavailableError, get_anomaly_model
from app.anomaly import model as model_module
from app.api.upload import get_anomaly_indexer, get_block_scorer, get_line_indexer
from app.main import app
from app.parsing import BglEventMatcher, EventMatcher

BGL_IDS = BglEventMatcher().event_ids
HDFS_IDS = EventMatcher().event_ids
NODE_A = "R02-M1-N0-C:J12-U11"
NODE_B = "R04-M1-N4-I:J18-U11"
PREFIX = "{epoch} 2005.06.03 {node} 2005-06-03-15.42.50.{micro:06d} {node} RAS KERNEL INFO "
B77 = "instruction cache parity error corrected"  # canonical B77
B107 = "rts internal error"  # canonical B107


def vector(event_ids: list[str], **counts: int) -> list[int]:
    return [counts.get(event_id, 0) for event_id in event_ids]


def write_model(path: Path, event_ids: list[str], name: str, vectors: list[list[int]]) -> Path:
    path.write_text(
        json.dumps(
            {
                "type": "lookup-rule",
                "name": name,
                "event_ids": event_ids,
                "normal_vectors": vectors,
            }
        )
    )
    return path


def bgl_model(path: Path, name: str = "bgl-test-model") -> Path:
    """A BGL model that has only ever seen a node with exactly one B77 event."""
    return write_model(path, BGL_IDS, name, [vector(BGL_IDS, B77=1)])


def hdfs_model(path: Path, name: str = "hdfs-test-model") -> Path:
    return write_model(path, HDFS_IDS, name, [vector(HDFS_IDS, E5=1)])


@pytest.fixture(autouse=True)
def fresh_model_cache() -> Iterator[None]:
    model_module._load_model.cache_clear()
    yield
    model_module._load_model.cache_clear()


@pytest.fixture(autouse=True)
def no_model_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MODEL_PATH", raising=False)
    monkeypatch.delenv("BGL_MODEL_PATH", raising=False)


# 1-6: choosing and loading the model


def test_US_8_T_4_a_valid_bgl_model_file_loads_through_bgl_model_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BGL_MODEL_PATH", str(bgl_model(tmp_path / "bgl.json")))

    assert get_anomaly_model("bgl").name == "bgl-test-model"


def test_US_8_T_4_the_default_bgl_path_is_read_from_the_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "repo"
    (root / "models").mkdir(parents=True)
    bgl_model(root / "models" / "bgl_lookup.json", name="from-the-default-path")
    (root / "backend").mkdir()
    monkeypatch.setattr(model_module, "REPO_ROOT", root)
    monkeypatch.chdir(root / "backend")  # where the README starts Uvicorn

    assert get_anomaly_model("bgl").name == "from-the-default-path"


def test_US_8_T_4_a_bgl_model_with_the_wrong_event_ids_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BGL_MODEL_PATH", str(hdfs_model(tmp_path / "wrong.json")))

    with pytest.raises(AnomalyModelUnavailableError):
        get_anomaly_model("bgl")


def test_US_8_T_4_an_hdfs_model_path_holding_a_bgl_model_is_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("MODEL_PATH", str(bgl_model(tmp_path / "wrong.json")))

    with pytest.raises(AnomalyModelUnavailableError):
        get_anomaly_model("hdfs")


def test_US_8_T_4_a_missing_bgl_file_fails_and_adding_it_fixes_the_next_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "later.json"
    monkeypatch.setenv("BGL_MODEL_PATH", str(path))

    with pytest.raises(AnomalyModelUnavailableError):
        get_anomaly_model("bgl")

    bgl_model(path)
    assert get_anomaly_model("bgl").name == "bgl-test-model"


def test_US_8_T_4_the_hdfs_model_is_still_the_default_and_never_the_bgl_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("MODEL_PATH", str(hdfs_model(tmp_path / "hdfs.json")))
    monkeypatch.setenv("BGL_MODEL_PATH", str(bgl_model(tmp_path / "bgl.json")))

    assert get_anomaly_model().name == "hdfs-test-model"
    assert get_anomaly_model("hdfs").name == "hdfs-test-model"
    assert get_anomaly_model("bgl").name == "bgl-test-model"


# 7-10: the upload


@pytest.fixture
def api() -> Iterator[tuple[TestClient, Mock, Mock]]:
    """The real endpoint and the real scorer; only the two indexers are fakes."""
    line_indexer = Mock(side_effect=lambda _file_id, lines: len(lines))
    anomaly_indexer = Mock(side_effect=lambda _file_id, blocks: len(blocks))
    app.dependency_overrides[get_line_indexer] = lambda: line_indexer
    app.dependency_overrides[get_anomaly_indexer] = lambda: anomaly_indexer
    try:
        with TestClient(app) as client:
            yield client, line_indexer, anomaly_indexer
    finally:
        for dependency in (get_line_indexer, get_anomaly_indexer, get_block_scorer):
            app.dependency_overrides.pop(dependency, None)


def bgl_file() -> bytes:
    """Node A has one B77 line (seen in training); node B has one B107 line (never seen)."""
    lines = [
        PREFIX.format(epoch=1117838570, node=NODE_A, micro=1) + B77,
        PREFIX.format(epoch=1117838571, node=NODE_B, micro=2) + B107,
        "not a BGL line",
    ]
    return "\n".join(lines).encode()


def upload(client: TestClient, name: str, content: bytes):
    return client.post("/api/logs/upload", files={"file": (name, content, "text/plain")})


def test_US_8_T_4_a_bgl_upload_flags_the_node_the_model_has_not_seen(
    api: tuple[TestClient, Mock, Mock], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client, _, _ = api
    monkeypatch.setenv("BGL_MODEL_PATH", str(bgl_model(tmp_path / "bgl.json")))

    response = upload(client, "bgl.log", bgl_file())

    assert response.status_code == 201
    body = response.json()
    assert body["format"] == "bgl"
    assert (body["blocks_total"], body["blocks_flagged"]) == (2, 1)  # two nodes, one flagged


def test_US_8_T_4_a_bgl_upload_stores_one_result_per_node_with_the_bgl_model_name(
    api: tuple[TestClient, Mock, Mock], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client, _, anomaly_indexer = api
    monkeypatch.setenv("BGL_MODEL_PATH", str(bgl_model(tmp_path / "bgl.json")))

    upload(client, "bgl.log", bgl_file())

    file_id, blocks = anomaly_indexer.call_args.args
    stored = {block.block_id: block for block in blocks}
    assert set(stored) == {f"bgl_node_{NODE_A}", f"bgl_node_{NODE_B}"}
    assert {block.model for block in blocks} == {"bgl-test-model"}
    assert [stored[f"bgl_node_{NODE_A}"].flagged, stored[f"bgl_node_{NODE_B}"].flagged] == [
        False,
        True,
    ]


@pytest.mark.parametrize("problem", ["missing", "wrong_ids"])
def test_US_8_T_4_an_unavailable_bgl_model_is_a_500_and_nothing_is_indexed(
    api: tuple[TestClient, Mock, Mock],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    problem: str,
) -> None:
    client, line_indexer, anomaly_indexer = api
    path = tmp_path / "bgl.json"
    if problem == "wrong_ids":
        hdfs_model(path)
    monkeypatch.setenv("BGL_MODEL_PATH", str(path))

    response = upload(client, "bgl.log", bgl_file())

    assert response.status_code == 500
    assert response.json() == {"detail": "The anomaly model is not available."}
    line_indexer.assert_not_called()
    anomaly_indexer.assert_not_called()


def test_US_8_T_4_an_hdfs_upload_is_unchanged_and_ignores_a_missing_bgl_model(
    api: tuple[TestClient, Mock, Mock], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client, _, anomaly_indexer = api
    monkeypatch.setenv("MODEL_PATH", str(hdfs_model(tmp_path / "hdfs.json")))
    monkeypatch.setenv("BGL_MODEL_PATH", str(tmp_path / "missing-bgl.json"))
    content = (Path(__file__).parent / "fixtures" / "hdfs_mixed.log").read_bytes()

    response = upload(client, "hdfs.log", content)

    assert response.status_code == 201
    assert response.json()["format"] == "hdfs"
    _, blocks = anomaly_indexer.call_args.args
    assert blocks and all(block.block_id.startswith("blk_") for block in blocks)
    assert {block.model for block in blocks} == {"hdfs-test-model"}


def test_US_8_T_4_the_scorer_is_given_the_detected_format(
    api: tuple[TestClient, Mock, Mock],
) -> None:
    client, _, _ = api
    scorer = Mock(return_value=[])
    app.dependency_overrides[get_block_scorer] = lambda: scorer
    hdfs = (Path(__file__).parent / "fixtures" / "hdfs_mixed.log").read_bytes()

    upload(client, "hdfs.log", hdfs)
    upload(client, "bgl.log", bgl_file())

    assert [call.args[0] for call in scorer.call_args_list] == ["hdfs", "bgl"]
