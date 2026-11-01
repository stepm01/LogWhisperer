"""Guardrails for model-written OpenSearch queries (#67)."""

import pytest

from app.ask.guard import MAX_SIZE, MAX_TERMS_SIZE, UnsafeQueryError, guard_query

FILE_ID = "3f2a9c"
FILE_FILTER = {"term": {"file_id": FILE_ID}}
WARN = {"term": {"level": "WARN"}}


def rejected(raw, reason: str) -> None:
    with pytest.raises(UnsafeQueryError, match=reason):
        guard_query(raw, FILE_ID)


def test_wraps_the_query_in_the_file_filter() -> None:
    body = guard_query({"query": WARN, "size": 0}, FILE_ID)

    assert body == {
        "query": {"bool": {"filter": [FILE_FILTER], "must": [WARN]}},
        "size": 0,
        "track_total_hits": True,
        "timeout": "10s",
    }


def test_no_query_still_filters_on_the_file() -> None:
    body = guard_query({"size": 5}, FILE_ID)

    assert body["query"] == {"bool": {"filter": [FILE_FILTER]}}


def test_model_query_cannot_widen_the_file_filter() -> None:
    # A "should" clause can't OR its way out: the file filter sits beside it.
    body = guard_query(
        {"query": {"bool": {"should": [WARN, {"match_all": {}}]}}}, FILE_ID
    )

    assert body["query"]["bool"]["filter"] == [FILE_FILTER]


@pytest.mark.parametrize(
    "query",
    [
        {"term": {"file_id": "someone-else"}},
        {"bool": {"must_not": [{"term": {"file_id": FILE_ID}}]}},
        {"exists": {"field": "file_id"}},
    ],
)
def test_rejects_queries_that_mention_file_id(query) -> None:
    rejected({"query": query}, "must not use file_id")


def test_rejects_sorting_or_aggregating_on_file_id() -> None:
    rejected({"sort": [{"file_id": "asc"}]}, "must not use file_id")
    rejected(
        {"aggs": {"files": {"terms": {"field": "file_id"}}}}, "must not use file_id"
    )


@pytest.mark.parametrize(
    ("size", "expected"), [(5, 5), (MAX_SIZE, MAX_SIZE), (100_000, MAX_SIZE)]
)
def test_caps_size(size: int, expected: int) -> None:
    assert guard_query({"size": size}, FILE_ID)["size"] == expected


def test_missing_size_uses_the_default() -> None:
    assert guard_query({"query": WARN}, FILE_ID)["size"] == 20


@pytest.mark.parametrize("size", [-1, "10", 2.5, True, None])
def test_rejects_bad_sizes(size) -> None:
    rejected({"size": size}, "whole number")


@pytest.mark.parametrize(
    "key",
    ["_source", "aggregations", "from", "script_fields", "runtime_mappings", "index"],
)
def test_rejects_other_top_level_keys(key: str) -> None:
    rejected({"query": WARN, key: {}}, "Only query, aggs, size and sort")


@pytest.mark.parametrize("raw", [[WARN], "level:WARN", 42, None])
def test_rejects_non_objects(raw) -> None:
    rejected(raw, "JSON object")


@pytest.mark.parametrize(
    "raw",
    [
        {"query": {"script": {"script": {"source": "doc['pid'].value > 1"}}}},
        {"query": {"bool": {"filter": [WARN, {"script_score": {"query": WARN}}]}}},
        {"query": {"function_score": {"script_score": {"script": "1"}}}},
        {"aggs": {"x": {"scripted_metric": {"map_script": "state.x = 1"}}}},
        {"aggs": {"x": {"terms": {"field": "level", "script": "_value"}}}},
        {
            "aggs": {
                "x": {"terms": {"field": "level"}, "aggs": {"y": {"bucket_script": {}}}}
            }
        },
        {"sort": [{"_script": {"type": "number", "script": "1"}}]},
    ],
)
def test_rejects_scripts_anywhere(raw) -> None:
    rejected(raw, "Scripts are not allowed")


@pytest.mark.parametrize(
    "kind",
    ["query_string", "wildcard", "regexp", "fuzzy", "more_like_this", "percolate"],
)
def test_rejects_query_types_outside_the_allowlist(kind: str) -> None:
    rejected({"query": {kind: {"message": "x"}}}, f"Query type '{kind}' is not allowed")


def test_checks_clauses_nested_inside_bool() -> None:
    rejected(
        {
            "query": {
                "bool": {"must": [{"bool": {"should": [{"wildcard": {"raw": "*"}}]}}]}
            }
        },
        "'wildcard' is not allowed",
    )


def test_rejects_terms_lookup_into_another_index() -> None:
    lookup = {"index": "other", "id": "1", "path": "secrets"}
    rejected({"query": {"terms": {"level": lookup}}}, "terms needs a list")


@pytest.mark.parametrize(
    "query",
    [
        {"term": {"severity": "ERROR"}},
        {"match": {"message.keyword": "x"}},
        {"multi_match": {"query": "x", "fields": ["message", "host"]}},
        {"range": {"time": {"gte": "2008-11-09T00:00:00"}}},
    ],
)
def test_rejects_unknown_fields(query) -> None:
    rejected({"query": query}, "Unknown field")


@pytest.mark.parametrize(
    "query",
    [
        WARN,
        {"terms": {"level": ["WARN", "ERROR"]}},
        {"match": {"message": "deleting block"}},
        {"match_phrase": {"message": "not found"}},
        {"multi_match": {"query": "exception", "fields": ["message^2", "raw"]}},
        {
            "range": {
                "timestamp": {
                    "gte": "2008-11-10T03:00:00",
                    "lte": "2008-11-10T03:30:00",
                }
            }
        },
        {"exists": {"field": "block_ids"}},
        {"prefix": {"component": "dfs.DataNode"}},
        {
            "bool": {
                "filter": [WARN],
                "must_not": {"match": {"message": "Exception"}},
                "should": [{"term": {"pid": 143}}],
                "minimum_should_match": 1,
            }
        },
    ],
)
def test_accepts_allowed_queries(query) -> None:
    assert guard_query({"query": query}, FILE_ID)["query"]["bool"]["must"] == [query]


def test_accepts_aggregations_and_caps_terms_size() -> None:
    raw = {
        "size": 0,
        "aggs": {
            "per_component": {
                "terms": {"field": "component", "size": 10_000},
                "aggs": {"levels": {"terms": {"field": "level"}}},
            },
            "per_minute": {
                "date_histogram": {"field": "timestamp", "fixed_interval": "1m"}
            },
            "first": {"min": {"field": "timestamp"}},
            "blocks": {"cardinality": {"field": "block_ids"}},
        },
    }

    aggs = guard_query(raw, FILE_ID)["aggs"]

    assert aggs["per_component"]["terms"]["size"] == MAX_TERMS_SIZE
    assert set(aggs) == {"per_component", "per_minute", "first", "blocks"}


@pytest.mark.parametrize(
    ("aggs", "reason"),
    [
        (
            {"x": {"significant_terms": {"field": "level"}}},
            "'significant_terms' is not allowed",
        ),
        ({"x": {"top_hits": {"size": 1}}}, "'top_hits' is not allowed"),
        ({"x": {"terms": {"field": "host"}}}, "Unknown field"),
        ({"x": {"terms": {}}}, "Unknown field"),
        (
            {"x": {"terms": {"field": "level"}, "max": {"field": "pid"}}},
            "exactly one key",
        ),
        ({}, "named aggregations"),
        (
            {
                "a": {
                    "terms": {"field": "level"},
                    "aggs": {
                        "b": {
                            "terms": {"field": "pid"},
                            "aggs": {"c": {"max": {"field": "pid"}}},
                        }
                    },
                }
            },
            "at most 2 levels",
        ),
    ],
)
def test_rejects_bad_aggregations(aggs, reason: str) -> None:
    rejected({"size": 0, "aggs": aggs}, reason)


@pytest.mark.parametrize(
    "sort",
    [
        [{"line_no": "asc"}],
        [{"timestamp": {"order": "desc"}}, "line_no"],
        {"line_no": "desc"},
        ["_score"],
    ],
)
def test_accepts_sorts_on_sortable_fields(sort) -> None:
    body = guard_query({"sort": sort}, FILE_ID)

    assert body["sort"] == (sort if isinstance(sort, list) else [sort])


@pytest.mark.parametrize(
    ("sort", "reason"),
    [
        ([{"message": "asc"}], "text field 'message'"),
        ([{"line_no": "up"}], "asc or desc"),
        ([{"line_no": {"order": "asc", "missing": "_last"}}], "only set order"),
        ([{"host": "asc"}], "Unknown field"),
    ],
)
def test_rejects_bad_sorts(sort, reason: str) -> None:
    rejected({"sort": sort}, reason)
