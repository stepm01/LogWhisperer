"""OpenSearch cache for checked root-cause summaries (US-7-T-2)."""

from typing import Any

from opensearchpy import NotFoundError, OpenSearch, RequestError
from pydantic import ValidationError

from app.ask.summary import SummaryResult

INDEX_NAME = "summaries"
INDEX_BODY = {
    "mappings": {
        "properties": {
            "file_id": {"type": "keyword"},
            "block_id": {"type": "keyword"},
            "model": {"type": "keyword"},
            "status": {"type": "keyword"},
            "sentences": {
                "type": "object",
                "properties": {
                    "text": {"type": "text"},
                    "line_nos": {"type": "integer"},
                },
            },
        }
    }
}


def summary_id(file_id: str, block_id: str, model: str) -> str:
    """Stable cache key for one file, block and configured model."""
    return f"{file_id}:{block_id}:{model}"


def _source(
    file_id: str, block_id: str, result: SummaryResult
) -> dict[str, Any]:
    return {
        "file_id": file_id,
        "block_id": block_id,
        "model": result.model,
        "status": result.status,
        "sentences": [sentence.model_dump() for sentence in result.sentences],
    }


def _validated_result(
    source: dict[str, Any], file_id: str, block_id: str, model: str
) -> SummaryResult:
    """Validate identifiers and the checked-result invariants on cached data."""
    if (
        source.get("file_id") != file_id
        or source.get("block_id") != block_id
        or source.get("model") != model
    ):
        raise RuntimeError("OpenSearch returned a summary for the wrong cache key.")
    try:
        result = SummaryResult.model_validate(source)
    except ValidationError as exc:
        raise RuntimeError("OpenSearch returned an invalid cached summary.") from exc
    if (result.status == "summarized") != bool(result.sentences):
        raise RuntimeError("OpenSearch returned an invalid cached summary status.")
    return result


def read_summary(
    client: OpenSearch, file_id: str, block_id: str, model: str
) -> SummaryResult | None:
    """Return a checked cached result, or None when the index/document is absent."""
    try:
        response = client.get(
            index=INDEX_NAME,
            id=summary_id(file_id, block_id, model),
        )
    except NotFoundError:
        return None
    source = response.get("_source")
    if not isinstance(source, dict):
        raise RuntimeError("OpenSearch returned an invalid cached summary.")
    return _validated_result(source, file_id, block_id, model)


def _ensure_index(client: OpenSearch) -> None:
    """Create the summaries index once; tolerate a concurrent creator."""
    if client.indices.exists(index=INDEX_NAME):
        return
    try:
        client.indices.create(index=INDEX_NAME, body=INDEX_BODY)
    except RequestError as exc:
        if exc.error != "resource_already_exists_exception":
            raise


def store_summary(
    client: OpenSearch, file_id: str, block_id: str, result: SummaryResult
) -> None:
    """Store one checked result and wait until later requests can read it."""
    _ensure_index(client)
    response = client.index(
        index=INDEX_NAME,
        id=summary_id(file_id, block_id, result.model),
        body=_source(file_id, block_id, result),
        refresh="wait_for",
    )
    if response.get("result") not in {"created", "updated"}:
        raise RuntimeError("OpenSearch did not store the summary.")
