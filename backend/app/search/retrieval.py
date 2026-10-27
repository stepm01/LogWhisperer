"""Read log pages, including pages beyond OpenSearch's default result window."""

from typing import Any

from opensearchpy import NotFoundError, OpenSearch

from app.models import LogLine
from app.search.client import get_client
from app.search.mapping import INDEX_NAME
from app.search.queries import LogFilters, build_logs_query

RESULT_WINDOW = 10_000


def _search(client: OpenSearch, body: dict[str, Any]) -> dict[str, Any]:
    """Reject partial or timed-out results instead of reporting a complete page."""
    response = client.search(
        index=INDEX_NAME, body=body, allow_partial_search_results=False
    )
    if response.get("timed_out") or response["_shards"]["failed"]:
        raise RuntimeError("OpenSearch returned incomplete log results.")
    return response


def _read_page(
    client: OpenSearch, file_id: str, page: int, page_size: int, filters: LogFilters
) -> tuple[int, list[LogLine]]:
    """Fetch an already-validated page without exposing cursors over HTTP."""
    query = build_logs_query(file_id, filters)
    offset = (page - 1) * page_size
    if offset + page_size <= RESULT_WINDOW:
        response = _search(client, {**query, "from": offset, "size": page_size})
        return response["hits"]["total"]["value"], [
            LogLine.model_validate(hit["_source"]) for hit in response["hits"]["hits"]
        ]

    # Count first so an arbitrarily large page can return empty without seeking.
    response = _search(client, {**query, "size": 0})
    total = response["hits"]["total"]["value"]
    if offset >= total:
        return total, []

    remaining = offset
    cursor = None
    while remaining:
        body = {
            **query,
            "size": min(remaining, RESULT_WINDOW),
            "_source": False,
            "track_total_hits": False,
        }
        if cursor is not None:
            body["search_after"] = cursor
        hits = _search(client, body)["hits"]["hits"]
        if not hits:
            # The file may have changed between requests; do not loop forever.
            return total, []
        cursor = hits[-1]["sort"]
        remaining -= len(hits)

    response = _search(
        client,
        {**query, "size": page_size, "search_after": cursor, "track_total_hits": False},
    )
    return total, [
        LogLine.model_validate(hit["_source"]) for hit in response["hits"]["hits"]
    ]


def read_logs(
    file_id: str, page: int, page_size: int, filters: LogFilters = LogFilters()
) -> tuple[int, list[LogLine]]:
    """Return an exact total and a page for parameters validated by the endpoint.

    Unknown files, including an installation with no logs index yet, return an
    empty page. Deep pages seek through sort values without loading the skipped
    raw documents. Each request owns and closes its client. Uploaded files are
    normally immutable; concurrent edits may change results between requests.
    The same filters apply to the exact count, all cursor seeks, and the page.
    """
    client = get_client()
    try:
        return _read_page(client, file_id, page, page_size, filters)
    except NotFoundError as exc:
        if exc.error != "index_not_found_exception":
            raise
        return 0, []
    finally:
        client.close()
