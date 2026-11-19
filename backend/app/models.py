"""Shared data models for parsed and indexed log lines."""

from datetime import datetime

from pydantic import BaseModel


class ParsedLine(BaseModel):
    """A log line after parsing, including its original text."""

    line_no: int
    timestamp: datetime | None
    pid: int | None
    level: str | None
    component: str | None
    message: str | None
    raw: str
    parsed: bool
    block_ids: list[str] = []
    event_id: str | None = None


class LogLine(ParsedLine):
    """A parsed log line associated with an uploaded file."""

    file_id: str
