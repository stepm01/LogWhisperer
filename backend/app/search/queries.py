"""Pure query construction shared by log retrieval requests."""

from typing import Any


def build_logs_query(file_id: str) -> dict[str, Any]:
    """Scope results to one file, with exact counts and stable line ordering."""
    return {
        "query": {"bool": {"filter": [{"term": {"file_id": file_id}}]}},
        "sort": [{"line_no": "asc"}],
        "track_total_hits": True,
    }
