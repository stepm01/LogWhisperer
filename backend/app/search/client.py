"""OpenSearch client configuration."""

import os

from opensearchpy import OpenSearch


def get_client() -> OpenSearch:
    """Create a client from OPENSEARCH_URL; the caller must close it after use."""
    return OpenSearch(
        hosts=[os.environ.get("OPENSEARCH_URL", "http://localhost:9200")],
        timeout=60,
    )
