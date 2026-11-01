"""Tests for check_setup.py; no network, keys or real .env needed."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import check_setup

FILLED = {
    "WANDB_API_KEY": "key",
    "WANDB_ENTITY": "team",
    "HF_TOKEN": "token",
    "HF_REPO": "team/logwhisperer-models",
}


def test_nothing_missing_when_all_filled() -> None:
    assert check_setup.missing_variables(FILLED) == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("WANDB_API_KEY", ""),
        ("HF_TOKEN", "   "),
        ("WANDB_ENTITY", "TEAM"),
        ("HF_REPO", "TEAM/logwhisperer-models"),
    ],
)
def test_empty_or_placeholder_counts_as_missing(name: str, value: str) -> None:
    assert check_setup.missing_variables({**FILLED, name: value}) == [name]


def test_lists_every_missing_variable_in_order() -> None:
    assert check_setup.missing_variables({}) == list(check_setup.REQUIRED)


@pytest.mark.parametrize(
    "repo_id",
    ["logwhisperer-models", "/models", "team/", "a/b/c"],
)
def test_rejects_bad_repo_ids(repo_id: str) -> None:
    with pytest.raises(ValueError, match="owner/name"):
        check_setup.check_repo_id(repo_id)


def test_accepts_owner_slash_name() -> None:
    check_setup.check_repo_id("my-org/logwhisperer-models")


def test_main_names_the_missing_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in check_setup.REQUIRED:
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("WANDB_API_KEY=key\nHF_REPO=TEAM/logwhisperer-models\n")

    with pytest.raises(SystemExit, match="WANDB_ENTITY, HF_TOKEN, HF_REPO"):
        check_setup.main(env_file)


def test_main_rejects_a_bad_repo_before_any_network_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in {**FILLED, "HF_REPO": "no-slash"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(check_setup, "upload_test_file", pytest.fail)

    with pytest.raises(SystemExit, match="owner/name"):
        check_setup.main(tmp_path / "missing.env")
