"""Check your Weights & Biases and Hugging Face setup (#58).

Logs a tiny test run to the team W&B project and uploads a small text file to
the team's Hugging Face model repo, then prints both links. Reads the keys from
the repo-root .env (copy .env.example). See training/README.md.

Usage (from the repo root):
    training/.venv/bin/python training/check_setup.py
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIRED = ("WANDB_API_KEY", "WANDB_ENTITY", "HF_TOKEN", "HF_REPO")
WANDB_PROJECT = "logwhisperer"  # logging.wandb_project in configs/example.yaml


def missing_variables(env: Mapping[str, str]) -> list[str]:
    """Return the required variables that are unset, empty or still a placeholder."""
    return [name for name in REQUIRED if _unfilled(env.get(name, "").strip())]


def _unfilled(value: str) -> bool:
    """True for "" and for the TEAM placeholders copied from .env.example."""
    return value in ("", "TEAM") or value.startswith("TEAM/")


def check_repo_id(repo_id: str) -> None:
    """HF_REPO must look like owner/name, for example my-org/logwhisperer-models."""
    owner, _, name = repo_id.partition("/")
    if not owner or not name or "/" in name:
        raise ValueError(f"HF_REPO must look like owner/name, got {repo_id!r}.")


def log_test_run(entity: str, user: str) -> str:
    """Log a three-step test run to the team project; return its URL."""
    import wandb

    run = wandb.init(
        entity=entity,
        project=WANDB_PROJECT,
        name=f"setup-check-{user}",
        job_type="setup-check",
        tags=["setup-check"],
        config={"purpose": "setup check (#58)"},
    )
    for step in range(3):
        run.log({"loss": 1 / (step + 1)})
    url = run.url
    run.finish()
    return url


def upload_test_file(repo_id: str, token: str) -> tuple[str, str]:
    """Upload setup-checks/<your HF name>.txt to the repo; return (your name, commit URL)."""
    from huggingface_hub import HfApi

    api = HfApi(token=token)
    user = api.whoami()["name"]
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    info = api.upload_file(
        path_or_fileobj=f"Setup check by {user} at {stamp}\n".encode(),
        path_in_repo=f"setup-checks/{user}.txt",
        repo_id=repo_id,
        repo_type="model",
        commit_message=f"Setup check by {user} (#58)",
    )
    return user, info.commit_url


def main(env_file: Path = REPO_ROOT / ".env") -> None:
    from dotenv import load_dotenv

    load_dotenv(env_file)
    missing = missing_variables(os.environ)
    if missing:
        sys.exit(
            f"Missing in {env_file}: {', '.join(missing)}. "
            "Copy .env.example to .env and fill it in (see training/README.md)."
        )
    try:
        check_repo_id(os.environ["HF_REPO"])
    except ValueError as error:
        sys.exit(str(error))

    from huggingface_hub.errors import HfHubHTTPError
    from wandb.errors import Error as WandbError

    try:
        user, commit_url = upload_test_file(
            os.environ["HF_REPO"], os.environ["HF_TOKEN"]
        )
    except HfHubHTTPError as error:
        sys.exit(
            f"Hugging Face upload failed: {error}\n"
            "Check HF_REPO, that HF_TOKEN has write access, and that you joined the organization."
        )
    print(f"Hugging Face: uploaded setup-checks/{user}.txt -> {commit_url}")

    try:
        run_url = log_test_run(os.environ["WANDB_ENTITY"], user)
    except WandbError as error:
        sys.exit(
            f"W&B run failed: {error}\n"
            "Check WANDB_API_KEY, WANDB_ENTITY, and that you accepted the team invite."
        )
    print(f"Weights & Biases: test run -> {run_url}")
    print("Setup works.")


if __name__ == "__main__":
    main()
