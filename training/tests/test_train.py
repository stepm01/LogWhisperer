"""Tests for train.py's helpers: W&B and Hugging Face are faked, no keys or network."""

import sys
import types
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("yaml")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import train

CONFIG = {
    "run_name": "test-run",
    "logging": {"wandb_entity": "team-from-config", "wandb_project": "logwhisperer"},
    "output": {"hf_repo": "team/repo-from-config"},
}


@pytest.fixture
def fake_wandb(monkeypatch: pytest.MonkeyPatch) -> dict:
    calls: dict = {}
    module = types.ModuleType("wandb")
    module.init = lambda **kwargs: calls.update(kwargs) or "run"
    monkeypatch.setitem(sys.modules, "wandb", module)
    return calls


def test_wandb_goes_offline_without_a_key(monkeypatch: pytest.MonkeyPatch, fake_wandb: dict) -> None:
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.delenv("WANDB_MODE", raising=False)
    monkeypatch.delenv("WANDB_ENTITY", raising=False)
    train.start_wandb(CONFIG)
    assert train.os.environ["WANDB_MODE"] == "offline"
    assert fake_wandb["entity"] == "team-from-config"
    assert fake_wandb["project"] == "logwhisperer"
    assert fake_wandb["name"] == "test-run"


def test_wandb_keeps_a_mode_someone_chose(monkeypatch: pytest.MonkeyPatch, fake_wandb: dict) -> None:
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("WANDB_MODE", "disabled")
    train.start_wandb(CONFIG)
    assert train.os.environ["WANDB_MODE"] == "disabled"


def test_wandb_entity_from_env_wins(monkeypatch: pytest.MonkeyPatch, fake_wandb: dict) -> None:
    monkeypatch.setenv("WANDB_API_KEY", "key")
    monkeypatch.setenv("WANDB_ENTITY", "team-from-env")
    train.start_wandb(CONFIG)
    assert fake_wandb["entity"] == "team-from-env"


def test_no_upload_without_a_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("HF_TOKEN", raising=False)
    assert train.upload_model(tmp_path, CONFIG) is None


def test_upload_puts_the_run_folder_under_its_name(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    uploads = []

    class FakeApi:
        def __init__(self, token: str) -> None:
            self.token = token

        def upload_folder(self, **kwargs) -> None:
            uploads.append({"token": self.token, **kwargs})

    module = types.ModuleType("huggingface_hub")
    module.HfApi = FakeApi
    monkeypatch.setitem(sys.modules, "huggingface_hub", module)
    monkeypatch.setenv("HF_TOKEN", "token")
    monkeypatch.setenv("HF_REPO", "team/repo-from-env")

    url = train.upload_model(tmp_path, CONFIG)

    assert uploads == [
        {
            "token": "token",
            "repo_id": "team/repo-from-env",
            "folder_path": str(tmp_path),
            "path_in_repo": "test-run",
            "commit_message": "Add test-run",
        }
    ]
    assert url == "https://huggingface.co/team/repo-from-env/tree/main/test-run"


def test_count_vectors() -> None:
    matrix = train.count_vectors([np.array([1, 1, 2]), np.array([], dtype=np.int8)], num_events=2)
    assert matrix.tolist() == [[0, 2, 1], [0, 0, 0]]


def test_lookup_rule_flags_vectors_no_normal_training_block_had() -> None:
    counts = {
        "train": np.array([[1, 0], [0, 1]]),
        "validation": np.array([[1, 0], [2, 0]]),
        "test": np.array([[0, 1], [5, 5]]),
    }
    labels = {"train": np.array([0, 1]), "validation": np.array([0, 1]), "test": np.array([0, 1])}
    # [0, 1] was only seen in an anomalous training block, so it still counts as unseen
    result = train.lookup_rule(counts, labels)
    assert result["validation"]["f1"] == 1.0
    assert result["test"] == {"precision": 0.5, "recall": 1.0, "f1": 2 / 3}
