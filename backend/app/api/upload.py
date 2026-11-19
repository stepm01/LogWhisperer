"""Log file upload endpoint."""

from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from opensearchpy import OpenSearchException
from pydantic import BaseModel

from app.anomaly import (
    AnomalyModelUnavailableError,
    BlockResult,
    get_anomaly_model,
    index_anomalies,
    score_blocks,
)
from app.models import ParsedLine
from app.parsing import parse_line
from app.search import index_lines

router = APIRouter()

MAX_FILE_SIZE_BYTES = 200 * 1024 * 1024
ALLOWED_EXTENSIONS = {".log", ".txt"}
LineIndexer = Callable[[str, list[ParsedLine]], int]
BlockScorer = Callable[[list[ParsedLine]], list[BlockResult]]
AnomalyIndexer = Callable[[str, list[BlockResult]], int]


class UploadResponse(BaseModel):
    """Summary of a successfully uploaded, indexed and scored log file."""

    file_id: str
    filename: str
    lines_total: int
    lines_parsed: int
    lines_unparsed: int
    blocks_total: int
    blocks_flagged: int


def get_line_indexer() -> LineIndexer:
    """Provide log indexing through a dependency that tests can override."""
    return index_lines


def get_block_scorer() -> BlockScorer:
    """Provide block scoring through a dependency that tests can override.

    The model loads when the scorer is called, not when this dependency is
    built, so a missing model file can't turn a bad upload's 400 into a 500.
    """

    def scorer(lines: list[ParsedLine]) -> list[BlockResult]:
        return score_blocks(lines, get_anomaly_model())

    return scorer


def get_anomaly_indexer() -> AnomalyIndexer:
    """Provide anomaly storage through a dependency that tests can override."""
    return index_anomalies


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
    scorer: Annotated[BlockScorer, Depends(get_block_scorer)],
    anomaly_indexer: Annotated[AnomalyIndexer, Depends(get_anomaly_indexer)],
) -> UploadResponse:
    """Parse, score and index an uploaded .log or .txt file.

    Blocks are scored before anything is written, so an unavailable model
    leaves no half-uploaded file. If storing the anomalies fails after the
    lines were indexed, the lines stay indexed and the upload returns 500.
    """
    filename = file.filename or ""
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .log and .txt files are supported.",
        )

    parsed_lines = _parse_upload(file)
    file_id = uuid4().hex

    try:
        blocks = scorer(parsed_lines)
    except AnomalyModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The anomaly model is not available.",
        ) from exc

    try:
        indexer(file_id, parsed_lines)
        anomaly_indexer(file_id, blocks)
    except (OpenSearchException, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR) from exc

    lines_parsed = sum(line.parsed for line in parsed_lines)
    return UploadResponse(
        file_id=file_id,
        filename=filename,
        lines_total=len(parsed_lines),
        lines_parsed=lines_parsed,
        lines_unparsed=len(parsed_lines) - lines_parsed,
        blocks_total=len(blocks),
        blocks_flagged=sum(block.flagged for block in blocks),
    )
