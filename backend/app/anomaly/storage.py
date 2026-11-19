"""The ``anomalies`` index: one document per (file_id, block_id)."""

from collections.abc import Sequence

from opensearchpy import RequestError, helpers

from app.anomaly.scoring import BlockResult
from app.search.client import get_client

INDEX_NAME = "anomalies"
INDEX_BODY = {
    "mappings": {
        "properties": {
            "file_id": {"type": "keyword"},
            "block_id": {"type": "keyword"},
            "score": {"type": "float"},
            "flagged": {"type": "boolean"},
            "first_line": {"type": "integer"},
            "last_line": {"type": "integer"},
            "line_count": {"type": "integer"},
            "model": {"type": "keyword"},
        }
    }
}


def index_anomalies(file_id: str, blocks: Sequence[BlockResult]) -> int:
    """Index scored blocks and return their count after refreshing them for search.

    Creates the index with the agreed mapping when missing. Document IDs are
    ``"{file_id}:{block_id}"``, so retrying the same file ID overwrites instead of
    duplicating. Empty input returns zero without contacting OpenSearch.
    OpenSearch and bulk errors propagate; earlier batches are not rolled back.
    """
    if not blocks:
        return 0

    client = get_client()
    try:
        if not client.indices.exists(index=INDEX_NAME):
            try:
                client.indices.create(index=INDEX_NAME, body=INDEX_BODY)
            except RequestError as exc:
                if exc.error != "resource_already_exists_exception":
                    raise

        indexed, failed = helpers.bulk(
            client,
            (
                {
                    "_index": INDEX_NAME,
                    "_id": f"{file_id}:{block.block_id}",
                    "_source": {
                        "file_id": file_id,
                        "block_id": block.block_id,
                        "score": block.score,
                        "flagged": block.flagged,
                        "first_line": block.first_line,
                        "last_line": block.last_line,
                        "line_count": block.line_count,
                        "model": block.model,
                    },
                }
                for block in blocks
            ),
            chunk_size=2000,
            stats_only=True,
            refresh=False,
        )
        if failed or indexed != len(blocks):
            raise RuntimeError(f"Only {indexed} of {len(blocks)} blocks were indexed.")

        refresh = client.indices.refresh(index=INDEX_NAME)
        if refresh["_shards"]["failed"]:
            raise RuntimeError("Failed to refresh anomalies after indexing.")
        return indexed
    finally:
        client.close()
