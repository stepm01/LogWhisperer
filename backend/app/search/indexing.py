"""Bulk indexing for parsed log uploads."""

from opensearchpy import OpenSearch, RequestError, helpers

from app.models import ParsedLine
from app.search.client import get_client
from app.search.mapping import INDEX_BODY, INDEX_NAME


def _ensure_index(client: OpenSearch) -> None:
    """Create the index or add event_id to an existing Sprint 1 index."""
    if not client.indices.exists(index=INDEX_NAME):
        try:
            client.indices.create(index=INDEX_NAME, body=INDEX_BODY)
            return
        except RequestError as exc:
            if exc.error != "resource_already_exists_exception":
                raise

    # Set the type before bulk indexing: dynamic mapping would infer text.
    response = client.indices.put_mapping(
        index=INDEX_NAME,
        body={
            "properties": {"event_id": INDEX_BODY["mappings"]["properties"]["event_id"]}
        },
    )
    if not response["acknowledged"]:
        raise RuntimeError("Failed to update the logs event_id mapping.")


def index_lines(file_id: str, lines: list[ParsedLine]) -> int:
    """Index lines and return their count after refreshing them for search.

    Creates the logs index with the agreed mapping when needed, or adds the
    event_id keyword mapping to an existing index. Empty input returns zero
    without contacting OpenSearch. Documents are sent in batches of up to 2,000
    and use stable IDs, so retrying the same file ID overwrites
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
