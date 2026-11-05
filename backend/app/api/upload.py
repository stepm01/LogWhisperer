"""Log file upload endpoint."""

from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from opensearchpy import OpenSearchException
from pydantic import BaseModel

from app.models import ParsedLine
from app.parsing import parse_line
from app.search import index_lines

router = APIRouter()

MAX_FILE_SIZE_BYTES = 200 * 1024 * 1024
ALLOWED_EXTENSIONS = {".log", ".txt"}
LineIndexer = Callable[[str, list[ParsedLine]], int]


class UploadResponse(BaseModel):
    """Summary of a successfully uploaded and indexed log file."""

    file_id: str
    filename: str
    lines_total: int
    lines_parsed: int
    lines_unparsed: int


def get_line_indexer() -> LineIndexer:
    """Provide log indexing through a dependency that tests can override."""
    return index_lines


def _parse_upload(file: UploadFile) -> list[ParsedLine]:
    """Read, size-check, and parse an uploaded file line by line."""
    parsed_lines: list[ParsedLine] = []
    bytes_read = 0

    for line_no, raw_line in enumerate(file.file, start=1):
        bytes_read += len(raw_line)
        if bytes_read > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                detail="File is larger than 200 MB.",
            )
        parsed_lines.append(
            parse_line(raw_line.decode("utf-8", errors="replace"), line_no)
        )

    if bytes_read == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is empty.",
        )

    return parsed_lines


@router.post(
    "/api/logs/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_logs(
    file: Annotated[UploadFile, File()],
    indexer: Annotated[LineIndexer, Depends(get_line_indexer)],
) -> UploadResponse:
    """Parse and index an uploaded .log or .txt file."""
    filename = file.filename or ""
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .log and .txt files are supported.",
        )

    parsed_lines = _parse_upload(file)
    file_id = uuid4().hex

    try:
        indexer(file_id, parsed_lines)
    except (OpenSearchException, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR) from exc

    lines_parsed = sum(line.parsed for line in parsed_lines)
    return UploadResponse(
        file_id=file_id,
        filename=filename,
        lines_total=len(parsed_lines),
        lines_parsed=lines_parsed,
        lines_unparsed=len(parsed_lines) - lines_parsed,
    )
