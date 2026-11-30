"""Count a file's lines per time bucket, by level or another field, for the timeline.

US-5-T-1 (lines per bucket and level), US-5-T-6 (flagged blocks per bucket) and
US-9-T-1 (group the counts by component or event ID).
"""

import copy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from opensearchpy import NotFoundError, OpenSearch

from app.search.anomalies import INDEX_NAME as ANOMALIES_INDEX
from app.search.client import get_client
from app.search.mapping import INDEX_NAME
from app.search.queries import LogFilters, build_logs_query

# Allowed bucket sizes, smallest first, with their length in seconds.
INTERVALS: dict[str, int] = {
    "1m": 60,
    "5m": 5 * 60,
    "15m": 15 * 60,
    "1h": 60 * 60,
    "6h": 6 * 60 * 60,
    "1d": 24 * 60 * 60,
}
MAX_BUCKETS = 200
DEFAULT_INTERVAL = "1m"
BUCKET_FORMAT = "yyyy-MM-dd'T'HH:mm:ss"
INTERVAL_ERROR = "interval must be one of 1m, 5m, 15m, 1h, 6h, 1d."
GROUP_LIMIT = 10  # groups listed per bucket; everything else is "other" (US-9-T-1)
GROUP_FIELDS = ("component", "event_id")  # group_by values besides the default, "level"
GROUP_BY_ERROR = "group_by must be one of level, component, event_id."
OTHER = "other"


@dataclass
class Histogram:
    """The bucket size used and one entry per bucket, oldest first."""

    interval: str
    buckets: list[dict[str, Any]] = field(default_factory=list)
    group_by: str | None = None  # "component" or "event_id" when buckets have groups


def parse_interval(value: str | None) -> str | None:
    """Return a requested interval, or None to choose one; reject unknown sizes."""
    if value is None:
        return None
    if value not in INTERVALS:
        raise ValueError(INTERVAL_ERROR)
    return value


def parse_group_by(value: str | None) -> str | None:
    """The field to group by, or None for the default (level); reject anything else."""
    if value is None or value == "level":
        return None
    if value not in GROUP_FIELDS:
        raise ValueError(GROUP_BY_ERROR)
    return value


def choose_interval(first: datetime, last: datetime) -> str:
    """The smallest interval giving at most MAX_BUCKETS UTC-aligned buckets, else 1d."""
    start, end = int(first.timestamp()), int(last.timestamp())
    for name, seconds in INTERVALS.items():
        if end // seconds - start // seconds + 1 <= MAX_BUCKETS:
            return name
    return "1d"


def _timestamped_query(file_id: str, filters: LogFilters) -> dict[str, Any]:
    """The /api/logs filters, plus "has a timestamp" so unparsed lines don't count."""
    query = copy.deepcopy(build_logs_query(file_id, filters)["query"])
    query["bool"]["filter"].append({"exists": {"field": "timestamp"}})
    return query


def build_range_query(file_id: str, filters: LogFilters) -> dict[str, Any]:
    """First and last matching timestamp, used to pick an interval."""
    return {
        "query": _timestamped_query(file_id, filters),
        "size": 0,
        "aggs": {
            "first": {"min": {"field": "timestamp"}},
            "last": {"max": {"field": "timestamp"}},
        },
    }


def build_top_groups_query(file_id: str, filters: LogFilters, group_by: str) -> dict[str, Any]:
    """The ``GROUP_LIMIT`` largest values of a field over every line the histogram counts.

    The same file scope, filters and timestamp rule as the line histogram, so the
    ranking is over the whole range, not per bucket. Ties go to the smaller value.
    """
    return {
        "query": _timestamped_query(file_id, filters),
        "size": 0,
        "aggs": {
            "groups": {
                "terms": {
                    "field": group_by,
                    "size": GROUP_LIMIT,
                    "order": [{"_count": "desc"}, {"_key": "asc"}],
                }
            }
        },
    }


def parse_top_groups(response: dict[str, Any]) -> list[str]:
    """The top values in rank order. An inexact result is incomplete, so it raises."""
    groups = response["aggregations"]["groups"]
    if groups.get("doc_count_error_upper_bound"):
        raise RuntimeError("OpenSearch returned inexact top groups.")
    return [bucket["key"] for bucket in groups["buckets"]]


def build_histogram_query(
    file_id: str,
    filters: LogFilters,
    interval: str,
    group_by: str | None = None,
    top_groups: list[str] | None = None,
) -> dict[str, Any]:
    """Lines per bucket and level (or per top group); empty buckets between the ends are kept.

    With ``group_by`` the buckets are split by ``top_groups`` instead of by level.
    """
    if group_by is None:
        sub_aggs: dict[str, Any] = {"levels": {"terms": {"field": "level", "size": 100}}}
    elif top_groups:
        sub_aggs = {
            "groups": {"terms": {"field": group_by, "size": len(top_groups), "include": top_groups}}
        }
    else:
        sub_aggs = {}  # no line has a value: every line is "other"
    histogram: dict[str, Any] = {
        "date_histogram": {
            "field": "timestamp",
            "fixed_interval": interval,
            "min_doc_count": 0,
            "format": BUCKET_FORMAT,
        }
    }
    if sub_aggs:
        histogram["aggs"] = sub_aggs
    return {
        "query": _timestamped_query(file_id, filters),
        "size": 0,
        "aggs": {"buckets": histogram},
    }


def build_flagged_query(file_id: str, filters: LogFilters, interval: str) -> dict[str, Any]:
    """Flagged blocks of one file per bucket of their first line's time (US-5-T-6).

    Only start and end apply, to ``first_timestamp``. Text, level and block
    filters describe lines, and the anomalies index has none. The interval and
    bucket format match the line histogram, so the buckets line up by start.
    """
    clauses: list[dict[str, Any]] = [
        {"term": {"file_id": file_id}},
        {"term": {"flagged": True}},
    ]
    bounds: dict[str, str] = {}
    if filters.start is not None:
        bounds["gte"] = filters.start.isoformat()
    if filters.end is not None:
        bounds["lte"] = filters.end.isoformat()
    if bounds:
        clauses.append({"range": {"first_timestamp": bounds}})
    return {
        "query": {"bool": {"filter": clauses}},
        "size": 0,
        "aggs": {
            "flagged": {
                "date_histogram": {
                    "field": "first_timestamp",
                    "fixed_interval": interval,
                    "min_doc_count": 1,
                    "format": BUCKET_FORMAT,
                }
            }
        },
    }


def parse_flagged(response: dict[str, Any]) -> dict[str, int]:
    """Bucket start -> number of flagged blocks that started in it."""
    return {
        bucket["key_as_string"]: bucket["doc_count"]
        for bucket in response["aggregations"]["flagged"]["buckets"]
    }


def parse_histogram(
    response: dict[str, Any],
    interval: str,
    group_by: str | None = None,
    top_groups: list[str] | None = None,
) -> Histogram:
    """Turn the date_histogram response into the API's bucket list.

    Raises RuntimeError when a bucket's level counts don't add up to its line
    count (more levels than the terms aggregation returns, or lines without a
    level), rather than reporting a total that silently drops lines.

    With ``group_by`` each bucket has ``groups`` instead of ``levels``: the
    ``top_groups`` that have lines in it, in rank order, plus ``other`` for every
    other line (including lines with no value). They always add up to ``total``.
    """
    buckets = []
    for bucket in response["aggregations"]["buckets"]["buckets"]:
        if group_by is not None:
            counted = {b["key"]: b["doc_count"] for b in bucket.get("groups", {}).get("buckets", [])}
            groups = {name: counted[name] for name in top_groups or [] if counted.get(name)}
            other = bucket["doc_count"] - sum(groups.values())
            if other < 0:
                raise RuntimeError("OpenSearch returned inconsistent group counts.")
            if other:
                groups[OTHER] = other
            buckets.append(
                {"start": bucket["key_as_string"], "total": bucket["doc_count"], "groups": groups}
            )
            continue
        levels = {b["key"]: b["doc_count"] for b in bucket["levels"]["buckets"]}
        if sum(levels.values()) != bucket["doc_count"]:
            raise RuntimeError("OpenSearch returned incomplete level counts.")
        buckets.append(
            {
                "start": bucket["key_as_string"],
                "total": sum(levels.values()),
                "levels": levels,
            }
        )
    return Histogram(interval=interval, buckets=buckets, group_by=group_by)


def _search(
    client: OpenSearch, body: dict[str, Any], index: str = INDEX_NAME
) -> dict[str, Any]:
    """Reject partial or timed-out results instead of reporting wrong counts."""
    response = client.search(index=index, body=body, allow_partial_search_results=False)
    if response.get("timed_out") or response["_shards"]["failed"]:
        raise RuntimeError("OpenSearch returned incomplete histogram results.")
    return response


def _epoch_ms(aggregation: dict[str, Any]) -> datetime | None:
    millis = aggregation.get("value")
    return None if millis is None else datetime.fromtimestamp(millis / 1000, UTC)


def _read_flagged(
    client: OpenSearch, file_id: str, filters: LogFilters, interval: str
) -> dict[str, int]:
    """Flagged counts by bucket start; a missing anomalies index means none."""
    try:
        response = _search(
            client, build_flagged_query(file_id, filters, interval), ANOMALIES_INDEX
        )
    except NotFoundError as exc:
        if exc.error != "index_not_found_exception":
            raise
        return {}
    return parse_flagged(response)


def read_histogram_with(
    client: OpenSearch,
    file_id: str,
    filters: LogFilters,
    interval: str | None,
    group_by: str | None = None,
) -> Histogram:
    """Run the range lookup, the line histogram and the flagged-block counts.

    With ``group_by`` ("component" or "event_id"), the top groups are looked up
    first and the buckets are split by them (US-9-T-1).

    Incomplete results raise RuntimeError. Every returned bucket gets a
    ``flagged`` count (0 when none), and no bucket is added for anomalies.
    """
    ranges = _search(client, build_range_query(file_id, filters))
    first = _epoch_ms(ranges["aggregations"]["first"])
    last = _epoch_ms(ranges["aggregations"]["last"])
    if first is None or last is None:
        return Histogram(interval=interval or DEFAULT_INTERVAL, group_by=group_by)
    chosen = interval or choose_interval(first, last)
    top_groups = None
    if group_by is not None:
        top_groups = parse_top_groups(
            _search(client, build_top_groups_query(file_id, filters, group_by))
        )
    response = _search(
        client, build_histogram_query(file_id, filters, chosen, group_by, top_groups)
    )
    histogram = parse_histogram(response, chosen, group_by, top_groups)
    if histogram.buckets:
        flagged = _read_flagged(client, file_id, filters, chosen)
        for bucket in histogram.buckets:
            bucket["flagged"] = flagged.get(bucket["start"], 0)
    return histogram


def read_histogram(
    file_id: str,
    filters: LogFilters = LogFilters(),
    interval: str | None = None,
    group_by: str | None = None,
) -> Histogram:
    """Histogram for one file; an unknown file or a missing index gives no buckets."""
    client = get_client()
    try:
        return read_histogram_with(client, file_id, filters, interval, group_by)
    except NotFoundError as exc:
        if exc.error != "index_not_found_exception":
            raise
        return Histogram(interval=interval or DEFAULT_INTERVAL, group_by=group_by)
    finally:
        client.close()
