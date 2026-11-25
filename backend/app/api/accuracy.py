"""The latest accuracy report for the Accuracy page (US-6-T-6)."""

import json
import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import (
    BaseModel,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    ValidationError,
)

router = APIRouter()

# eval/results/latest_report.json at the repository root, written by
# `python -m eval.report` (US-6-T-3).
DEFAULT_REPORT_PATH = (
    Path(__file__).resolve().parents[3] / "eval" / "results" / "latest_report.json"
)
NO_REPORT = "No accuracy report yet."
UNREADABLE = "The accuracy report can't be read."


class _Score(BaseModel):
    total: StrictInt = Field(ge=0)
    correct: StrictInt = Field(ge=0)


class _Questions(_Score):
    model: StrictStr
    set: StrictStr
    by_answer_type: dict[str, _Score]


class _Split(BaseModel):
    precision: StrictFloat
    recall: StrictFloat
    f1: StrictFloat


class _Detector(BaseModel):
    model: StrictStr
    splits: dict[str, _Split]


class _Report(BaseModel):
    """Every field the Accuracy page reads, with its type; extra fields are allowed."""

    generated_at: StrictStr
    questions: _Questions
    detector: _Detector


def get_accuracy_report() -> Path:
    """Where the accuracy report lives: ACCURACY_REPORT_PATH, or the default.

    A dependency so tests can point the endpoint at a temporary file.
    """
    configured = os.environ.get("ACCURACY_REPORT_PATH")
    return Path(configured) if configured else DEFAULT_REPORT_PATH


@router.get("/api/accuracy")
def accuracy(path: Annotated[Path, Depends(get_accuracy_report)]) -> dict[str, Any]:
    """Return the report's JSON unchanged; 404 before one exists, 500 if malformed.

    The report is read-only here: it is never written or regenerated.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=NO_REPORT) from None
    except (OSError, UnicodeDecodeError):
        raise HTTPException(status_code=500, detail=UNREADABLE) from None
    try:
        report = json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail=UNREADABLE) from None
    # Check the fields the page reads, so a malformed report is an error the
    # page can show (with Try again) rather than one that breaks the page.
    try:
        _Report.model_validate(report)
    except ValidationError:
        raise HTTPException(status_code=500, detail=UNREADABLE) from None
    return report
