"""Query and retrieve the scored blocks stored by the anomaly scorer (#63)."""

from typing import Any

from opensearchpy import NotFoundError, OpenSearch

from app.search.client import get_client

INDEX_NAME = "anomalies"
RESULT_WINDOW = 10_000
ITEM_FIELDS = [
    "block_id",
    "score",
    "flagged",
    "first_line",
    "last_line",
    "line_count",
    "first_timestamp",
    "last_timestamp",
]


def build_anomalies_query(file_id: str, flagged_only: bool = True) -> dict[str, Any]:
    """Scope all results to one file, with exact counts and a stable score order.

    post_filter filters hits and their total without filtering the model-name
    aggregation. A file with no flagged blocks can still report its model.
    """
    body: dict[str, Any] = {
        "query": {"term": {"file_id": file_id}},
        "sort": [{"score": "desc"}, {"block_id": "asc"}],
        "track_total_hits": True,
        "_source": list(ITEM_FIELDS),
        "aggs": {"model": {"terms": {"field": "model", "size": 1}}},
    }
    if flagged_only:
        body["post_filter"] = {"term": {"flagged": True}}
    return body


def _search(client: OpenSearch, body: dict[str, Any]) -> dict[str, Any]:
    """Reject incomplete results instead of returning misleading counts or pages."""
    response = client.search(
        index=INDEX_NAME, body=body, allow_partial_search_results=False
    )
    if (
        response.get("timed_out")
        or response["_shards"]["failed"]
        or (
            body["track_total_hits"]
            and response["hits"]["total"]["relation"] != "eq"
        )
    ):
        raise RuntimeError("OpenSearch returned incomplete anomaly results.")
    return response


def _metadata(response: dict[str, Any]) -> tuple[int, str]:
    buckets = response["aggregations"]["model"]["buckets"]
    return response["hits"]["total"]["value"], buckets[0]["key"] if buckets else ""


def _read_page(
    client: OpenSearch, file_id: str, page: int, page_size: int, flagged_only: bool
) -> tuple[int, str, list[dict[str, Any]]]:
    query = build_anomalies_query(file_id, flagged_only)
    offset = (page - 1) * page_size
    if offset + page_size <= RESULT_WINDOW:
        response = _search(client, {**query, "from": offset, "size": page_size})
        total, model = _metadata(response)
    else:
        # Count first so even an arbitrarily large empty page does not seek.
        summary = _search(client, {**query, "size": 0})
        total, model = _metadata(summary)
        if offset >= total:
            return total, model, []

        # Both sort values are needed: lookup-rule scores have many ties.
        seek_query = {**query, "track_total_hits": False}
        seek_query.pop("aggs")
        remaining = offset
        cursor = None
        while remaining:
            body = {
                **seek_query,
                "size": min(remaining, RESULT_WINDOW),
                "_source": False,
            }
            if cursor is not None:
                body["search_after"] = cursor
            hits = _search(client, body)["hits"]["hits"]
            if not hits:
                raise RuntimeError("Anomaly results changed during pagination.")
            cursor = hits[-1]["sort"]
            remaining -= len(hits)
        response = _search(
            client, {**seek_query, "size": page_size, "search_after": cursor}
        )

    return total, model, [hit["_source"] for hit in response["hits"]["hits"]]


def read_anomalies(
    file_id: str, page: int, page_size: int, flagged_only: bool = True
) -> tuple[int, str, list[dict[str, Any]]]:
    """Return total, model name, and one page for validated API parameters.

    Missing indices, unknown files and files without scored blocks return zero,
    an empty model name and no items. A known model is retained on empty filtered
    or out-of-range pages. Each call creates and closes its own search client;
    reading scores does not load or run an anomaly model.
    """
    client = get_client()
    try:
        return _read_page(client, file_id, page, page_size, flagged_only)
    except NotFoundError as exc:
        if exc.error != "index_not_found_exception":
            raise
        return 0, "", []
    finally:
        client.close()
