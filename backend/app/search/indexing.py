"""Bulk indexing for parsed log uploads."""

from opensearchpy import OpenSearch, RequestError, helpers

from app.models import ParsedLine
from app.search.client import get_client
from app.search.mapping import INDEX_BODY, INDEX_NAME


def _ensure_index(client: OpenSearch) -> None:
    """Create the agreed mapping, tolerating another upload creating it first."""
    if client.indices.exists(index=INDEX_NAME):
        return
    try:
        client.indices.create(index=INDEX_NAME, body=INDEX_BODY)
    except RequestError as exc:
        if exc.error != "resource_already_exists_exception":
            raise


def index_lines(file_id: str, lines: list[ParsedLine]) -> int:
    """Index lines and return their count after refreshing them for search.

    Creates the logs index with the agreed mapping when needed. Empty input
    returns zero without contacting OpenSearch. Documents are sent in batches
    of up to 2,000 and use stable IDs, so retrying the same file ID overwrites
    those lines instead of duplicating them. Input models are not modified.

    OpenSearch and bulk errors propagate to the caller. A failed operation may
    have indexed some documents; this function does not roll back earlier batches.
    """
    if not lines:
        return 0

    client = get_client()
    try:
        _ensure_index(client)
        indexed, failed = helpers.bulk(
            client,
            (
                {
                    "_index": INDEX_NAME,
                    "_id": f"{file_id}:{line.line_no}",
                    "_source": {**line.model_dump(mode="json"), "file_id": file_id},
                }
                for line in lines
            ),
            chunk_size=2000,
            stats_only=True,
            refresh=False,
        )
        if failed or indexed != len(lines):
            raise RuntimeError(
                f"Only {indexed} of {len(lines)} log lines were indexed."
            )

        refresh = client.indices.refresh(index=INDEX_NAME)
        if refresh["_shards"]["failed"]:
            raise RuntimeError("Failed to refresh logs after indexing.")
        return indexed
    finally:
        client.close()
