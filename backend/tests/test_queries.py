"""Filter contracts tested as pure functions, without a search service."""

from copy import deepcopy
from datetime import UTC, datetime

import pytest

from app.search.queries import (
    LogFilters,
    build_logs_query,
    parse_block_ids,
    parse_time_filter,
)

START = datetime(2008, 11, 9, 20, 36, tzinfo=UTC)
END = datetime(2008, 11, 9, 20, 37, tzinfo=UTC)


@pytest.mark.parametrize("with_q", [False, True], ids=["no-keyword", "keyword"])
@pytest.mark.parametrize("with_level", [False, True], ids=["no-level", "levels"])
@pytest.mark.parametrize("with_start", [False, True], ids=["no-start", "start"])
@pytest.mark.parametrize("with_end", [False, True], ids=["no-end", "end"])
@pytest.mark.parametrize("with_block", [False, True], ids=["no-block", "blocks"])
def test_each_filter_subset_combines_with_and(
    with_q: bool, with_level: bool, with_start: bool, with_end: bool, with_block: bool
) -> None:
    filters = LogFilters(
        q="Receiving" if with_q else None,
        level=("WARN", "ERROR") if with_level else (),
        start=START if with_start else None,
        end=END if with_end else None,
        block_ids=("blk_1", "blk_-2") if with_block else (),
    )

    query = build_logs_query("file-a", filters)

    assert query["sort"] == [{"line_no": "asc"}]
    assert query["track_total_hits"] is True
    clauses = query["query"]["bool"]
    expected_filters = [{"term": {"file_id": "file-a"}}]
    if with_level:
        # A terms clause selects either level; it must not require both.
        expected_filters.append({"terms": {"level": ["WARN", "ERROR"]}})
    if with_block:
        # Same for blocks: a line in either block matches.
        expected_filters.append({"terms": {"block_ids": ["blk_1", "blk_-2"]}})
    bounds = {}
    if with_start:
        bounds["gte"] = "2008-11-09T20:36:00+00:00"
    if with_end:
        bounds["lte"] = "2008-11-09T20:37:00+00:00"
    if bounds:
        expected_filters.append({"range": {"timestamp": bounds}})
    expected_clauses = {"filter": expected_filters}
    if with_q:
        expected_clauses["must"] = [
            {"multi_match": {"query": "Receiving", "fields": ["message", "raw"]}}
        ]
    assert clauses == expected_clauses


def test_default_query_scopes_sorts_and_counts_without_sharing_state() -> None:
    query = build_logs_query("file-a")
    assert query == {
        "query": {"bool": {"filter": [{"term": {"file_id": "file-a"}}]}},
        "sort": [{"line_no": "asc"}],
        "track_total_hits": True,
    }

    query["query"]["bool"]["filter"].clear()
    assert build_logs_query("file-b")["query"]["bool"]["filter"] == [
        {"term": {"file_id": "file-b"}}
    ]


@pytest.mark.parametrize("keyword", [None, "", " ", "\t\n"])
def test_blank_keyword_does_not_remove_other_constraints(keyword: str | None) -> None:
    filters = LogFilters(q=keyword, level=("ERROR",), start=START, end=END)

    assert build_logs_query("file-a", filters) == build_logs_query(
        "file-a", LogFilters(level=("ERROR",), start=START, end=END)
    )


def test_keyword_is_trimmed_but_preserves_internal_text() -> None:
    query = build_logs_query("file-a", LogFilters(q=" \tblock  missing\n"))

    assert query["query"]["bool"]["must"] == [
        {"multi_match": {"query": "block  missing", "fields": ["message", "raw"]}}
    ]


@pytest.mark.parametrize("levels", [("WARN",), ("WARN", "ERROR"), ("TRACE",)])
def test_level_selection_uses_exact_values(levels: tuple[str, ...]) -> None:
    query = build_logs_query("file-a", LogFilters(level=levels))

    assert query["query"]["bool"]["filter"] == [
        {"term": {"file_id": "file-a"}},
        {"terms": {"level": list(levels)}},
    ]


@pytest.mark.parametrize("end", [START, datetime(2008, 11, 9, 20, 35, tzinfo=UTC)])
def test_equal_and_reversed_bounds_remain_inclusive(end: datetime) -> None:
    query = build_logs_query("file-a", LogFilters(start=START, end=end))

    # Equal bounds include that instant. Reversed bounds stay contradictory
    # rather than silently swapping them or dropping a constraint.
    assert query["query"]["bool"]["filter"] == [
        {"term": {"file_id": "file-a"}},
        {"range": {"timestamp": {"gte": START.isoformat(), "lte": end.isoformat()}}},
    ]


def test_query_outputs_and_input_filters_are_independent() -> None:
    filters = LogFilters(q=" Receiving ", level=("WARN", "ERROR"), start=START, end=END)
    original_filters = deepcopy(filters)
    first = build_logs_query("file-a", filters)
    expected = deepcopy(first)
    second = build_logs_query("file-a", filters)

    first["query"]["bool"]["filter"][1]["terms"]["level"].append("INFO")
    first["query"]["bool"]["filter"][2]["range"]["timestamp"].clear()
    first["query"]["bool"]["must"][0]["multi_match"]["fields"].clear()
    first["sort"][0]["line_no"] = "desc"

    assert filters == original_filters
    assert second == expected
    assert build_logs_query("file-a", filters) == expected


@pytest.mark.parametrize("name", ["start", "end"])
@pytest.mark.parametrize(
    "value,expected",
    [
        (None, None),
        ("2008-11-09T20:36", START),
        ("2008-11-09T20:36:00", START),
        ("2008-11-09T20:36:00Z", START),
        ("2008-11-09T21:36:00+01:00", START),
        ("2008-11-09T12:36:00-08:00", START),
        ("2008-11-10T01:36:00+05:00", START),
        (
            "2008-11-09T20:36:00.123456Z",
            datetime(2008, 11, 9, 20, 36, 0, 123456, tzinfo=UTC),
        ),
    ],
)
def test_time_filter_normalizes_valid_dates_to_utc(
    name: str, value: str | None, expected: datetime | None
) -> None:
    parsed = parse_time_filter(value, name)

    assert parsed == expected
    if parsed is not None:
        assert parsed.tzinfo is UTC
        query = build_logs_query("file-a", LogFilters(**{name: parsed}))
        operator = "gte" if name == "start" else "lte"
        assert query["query"]["bool"]["filter"][1] == {
            "range": {"timestamp": {operator: expected.isoformat()}}
        }


@pytest.mark.parametrize("name", ["start", "end"])
@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "not-a-date",
        "2008-11-09",
        "1226262960",
        "2008-02-30T20:36:00Z",
        "2008-11-09T25:36:00Z",
        "2008-11-09T20:60:00Z",
        "2008-11-09T20:36:00+01:70",
        "2008-11-09T20:36:00+24:00",
    ],
)
def test_invalid_time_has_the_field_specific_error(name: str, value: str) -> None:
    with pytest.raises(ValueError) as caught:
        parse_time_filter(value, name)

    assert str(caught.value) == f"{name} must be an ISO 8601 date-time."


@pytest.mark.parametrize("values", [None, []])
def test_no_block_ids_means_no_block_filter(values: list[str] | None) -> None:
    assert parse_block_ids(values) == ()


def test_block_ids_keep_their_order() -> None:
    assert parse_block_ids(["blk_38865049064139660", "blk_-1608999687919862906"]) == (
        "blk_38865049064139660",
        "blk_-1608999687919862906",
    )


def test_block_id_limit_is_checked_before_format() -> None:
    with pytest.raises(ValueError) as caught:
        parse_block_ids(["bad"] * 201)

    assert str(caught.value) == "At most 200 block IDs are allowed."


@pytest.mark.parametrize("value", ["", "blk_", "blk_-", "blk_1x", "x_blk_1", "blk_1\n"])
def test_malformed_block_id_has_the_contract_error(value: str) -> None:
    with pytest.raises(ValueError) as caught:
        parse_block_ids(["blk_1", value])

    assert str(caught.value) == "block_id must be an HDFS block or BGL node ID."


def test_US_8_T_1_AC5_accepts_hdfs_and_bgl_unit_ids_together() -> None:
    values = ["blk_-42", "bgl_node_R02-M1-N0-C:J12-U11"]

    assert parse_block_ids(values) == tuple(values)
