"""US-9-T-1: group_by on GET /api/logs/histogram.

OpenSearch is replaced by an in-memory simulator that computes the aggregations
the code asks for from a small fixture, so the expected counts here come from
counting the fixture directly, not from canned responses.
"""

import json
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from opensearchpy import ConnectionError as SearchConnectionError

from app.api.histogram import get_histogram_reader
from app.main import app
from app.search.histogram import (
    BUCKET_FORMAT,
    GROUP_LIMIT,
    INTERVAL_ERROR,
    build_histogram_query,
    build_top_groups_query,
    parse_group_by,
    parse_top_groups,
    read_histogram_with,
)
from app.search.queries import LogFilters

FILE_ID = "file-a"
T0 = datetime(2008, 11, 9, 20, 30, tzinfo=UTC)
COMPLETE = {"timed_out": False, "_shards": {"total": 1, "successful": 1, "failed": 0}}
EMPTY_FLAGGED = {**COMPLETE, "aggregations": {"flagged": {"buckets": []}}}
ERROR = "group_by must be one of level, component, event_id."


def doc(minute: int, component: str | None, event_id: str | None, level: str = "INFO") -> dict:
    return {
        "timestamp": T0 + timedelta(minutes=minute, seconds=5),
        "component": component,
        "event_id": event_id,
        "level": level,
    }


def rows(minute: int, component: str | None, event_id: str | None, n: int, level: str = "INFO"):
    return [doc(minute, component, event_id, level) for _ in range(n)]


# Minute 0: A x5, B x3. Minute 1: no lines. Minute 2: A x2, C x4, D x1 (D has no event ID).
BASIC = (
    rows(0, "A", "E1", 5)
    + rows(0, "B", "E2", 3, "WARN")
    + rows(2, "A", "E1", 2)
    + rows(2, "C", "E3", 4, "ERROR")
    + rows(2, "D", None, 1)
)


class Simulator:
    """Answers the range lookup, the top-groups search, the line histogram and anomalies."""

    def __init__(self, docs: list[dict], fail: dict[str, Exception | dict] | None = None) -> None:
        self.docs = docs
        self.fail = fail or {}
        self.requests: list[tuple[str, str, dict, bool | None]] = []

    def search(
        self, index: str, body: dict, allow_partial_search_results: bool | None = None
    ) -> dict:
        aggs = body.get("aggs", {})
        kind = (
            "flagged" if index == "anomalies"
            else "range" if "first" in aggs
            else "top" if "groups" in aggs
            else "lines"
        )
        self.requests.append((kind, index, body, allow_partial_search_results))
        override = self.fail.get(kind)
        if isinstance(override, Exception):
            raise override
        response = getattr(self, f"_{kind}")(body)
        return {**response, **override} if isinstance(override, dict) else response

    def kinds(self) -> list[str]:
        return [kind for kind, *_ in self.requests]

    def _flagged(self, body: dict) -> dict:
        return EMPTY_FLAGGED

    def _range(self, body: dict) -> dict:
        stamps = [d["timestamp"].timestamp() * 1000 for d in self.docs]
        return {
            **COMPLETE,
            "aggregations": {
                "first": {"value": min(stamps) if stamps else None},
                "last": {"value": max(stamps) if stamps else None},
            },
        }

    def _top(self, body: dict) -> dict:
        spec = body["aggs"]["groups"]["terms"]
        counts = Counter(d[spec["field"]] for d in self.docs if d[spec["field"]] is not None)
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[: spec["size"]]
        return {
            **COMPLETE,
            "aggregations": {
                "groups": {
                    "doc_count_error_upper_bound": 0,
                    "buckets": [{"key": key, "doc_count": n} for key, n in ranked],
                }
            },
        }

    def _lines(self, body: dict) -> dict:
        spec = body["aggs"]["buckets"]["date_histogram"]
        seconds = {"1m": 60, "5m": 300, "15m": 900}[spec["fixed_interval"]]
        floor = lambda ts: int(ts.timestamp()) // seconds * seconds  # noqa: E731
        first, last = floor(min(d["timestamp"] for d in self.docs)), floor(
            max(d["timestamp"] for d in self.docs)
        )
        out = []
        for start in range(first, last + seconds, seconds):
            inside = [d for d in self.docs if floor(d["timestamp"]) == start]
            bucket: dict = {
                "key_as_string": datetime.fromtimestamp(start, UTC).strftime("%Y-%m-%dT%H:%M:%S"),
                "doc_count": len(inside),
            }
            for name, sub in body["aggs"]["buckets"].get("aggs", {}).items():
                terms = sub["terms"]
                values = Counter(d[terms["field"]] for d in inside if d[terms["field"]] is not None)
                if "include" in terms:
                    values = Counter({k: v for k, v in values.items() if k in terms["include"]})
                bucket[name] = {"buckets": [{"key": k, "doc_count": v} for k, v in values.items()]}
            out.append(bucket)
        return {**COMPLETE, "aggregations": {"buckets": {"buckets": out}}}


@pytest.fixture
def api() -> Iterator[tuple[TestClient, list[Simulator]]]:
    sims: list[Simulator] = []

    def reader(file_id, filters, interval, group_by=None):
        return read_histogram_with(sims[-1], file_id, filters, interval, group_by)

    app.dependency_overrides[get_histogram_reader] = lambda: reader
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, sims
    finally:
        app.dependency_overrides.pop(get_histogram_reader)


def get(api, docs=BASIC, fail=None, **params):
    client, sims = api
    sims.append(Simulator(docs, fail))
    return client.get("/api/logs/histogram", params={"file_id": FILE_ID, **params})


def direct_count(docs: list[dict], field: str) -> list[dict]:
    """What the buckets should hold, counted straight from the fixture."""
    overall = Counter(d[field] for d in docs if d[field] is not None)
    top = [k for k, _ in sorted(overall.items(), key=lambda i: (-i[1], i[0]))[:GROUP_LIMIT]]
    starts = sorted({int(d["timestamp"].timestamp()) // 60 * 60 for d in docs})
    expected = []
    for start in range(starts[0], starts[-1] + 60, 60):
        inside = [d for d in docs if int(d["timestamp"].timestamp()) // 60 * 60 == start]
        groups = {k: sum(1 for d in inside if d[field] == k) for k in top}
        groups = {k: n for k, n in groups.items() if n}
        other = len(inside) - sum(groups.values())
        if other:
            groups["other"] = other
        expected.append(
            {
                "start": datetime.fromtimestamp(start, UTC).strftime("%Y-%m-%dT%H:%M:%S"),
                "total": len(inside),
                "groups": groups,
                "flagged": 0,
            }
        )
    return expected


# 1: without group_by, and with group_by=level, nothing changes


@pytest.mark.parametrize("params", [{}, {"group_by": "level"}])
def test_US_9_T_1_without_group_by_or_with_level_the_response_is_todays(
    api, params: dict
) -> None:
    response = get(api, **params)

    body = response.json()
    assert response.status_code == 200
    assert set(body) == {"interval", "buckets"}  # no group_by key
    assert body["buckets"][0] == {
        "start": "2008-11-09T20:30:00",
        "total": 8,
        "levels": {"INFO": 5, "WARN": 3},
        "flagged": 0,
    }
    assert [set(b) for b in body["buckets"]] == [{"start", "total", "levels", "flagged"}] * 3
    assert api[1][-1].kinds() == ["range", "lines", "flagged"]  # no top-groups search


# 2-3: component and event_id, checked against a direct count


def test_US_9_T_1_group_by_component_matches_a_direct_count(api) -> None:
    response = get(api, group_by="component")

    body = response.json()
    assert response.status_code == 200
    assert body["group_by"] == "component"
    assert body["buckets"] == direct_count(BASIC, "component")
    # and the direct count itself is what we expect by eye:
    assert [b["groups"] for b in body["buckets"]] == [
        {"A": 5, "B": 3},
        {},
        {"A": 2, "C": 4, "D": 1},
    ]


def test_US_9_T_1_group_by_event_id_matches_a_direct_count(api) -> None:
    response = get(api, group_by="event_id")

    body = response.json()
    assert body["group_by"] == "event_id"
    assert body["buckets"] == direct_count(BASIC, "event_id")
    assert [b["groups"] for b in body["buckets"]] == [
        {"E1": 5, "E2": 3},
        {},
        {"E1": 2, "E3": 4, "other": 1},  # the line without an event ID is in "other"
    ]


# 4: the groups always add up


@pytest.mark.parametrize("group_by", ["component", "event_id"])
def test_US_9_T_1_the_groups_of_every_bucket_add_up_to_its_total(api, group_by: str) -> None:
    buckets = get(api, group_by=group_by).json()["buckets"]

    assert buckets
    assert all(sum(b["groups"].values()) == b["total"] for b in buckets)
    assert all("levels" not in b for b in buckets)


# 5: the 10 largest of the whole range, the rest in "other"


def twelve_components() -> list[dict]:
    # k01..k08: 12..5 lines, k09: 4, k10 and k11: 3 each (a tie), k12: 2. Two buckets.
    counts = {"k01": 12, "k02": 11, "k03": 10, "k04": 9, "k05": 8, "k06": 7, "k07": 6,
              "k08": 5, "k09": 4, "k10": 3, "k11": 3, "k12": 2}
    docs = []
    for name, n in counts.items():
        docs += rows(0, name, "E1", n - 1) + rows(1, name, "E1", 1)
    return docs


def test_US_9_T_1_only_the_ten_largest_groups_of_the_whole_range_are_listed(api) -> None:
    docs = twelve_components()

    buckets = get(api, docs=docs, group_by="component").json()["buckets"]

    listed = {name for b in buckets for name in b["groups"] if name != "other"}
    assert listed == {f"k{n:02d}" for n in range(1, 11)}  # k10 beats k11 on the tie
    assert buckets == direct_count(docs, "component")
    # k11 and k12 are not listed anywhere; their lines are in "other".
    assert sum(b["groups"]["other"] for b in buckets) == 3 + 2


def test_US_9_T_1_ties_are_broken_by_value_ascending() -> None:
    body = build_top_groups_query(FILE_ID, LogFilters(), "component")

    assert body["aggs"]["groups"]["terms"]["order"] == [{"_count": "desc"}, {"_key": "asc"}]
    assert body["aggs"]["groups"]["terms"]["size"] == GROUP_LIMIT == 10


# 6: lines with no value


def test_US_9_T_1_lines_with_no_value_for_the_field_are_counted_in_other(api) -> None:
    docs = rows(0, "A", None, 4) + rows(0, "A", "E1", 1)

    bucket = get(api, docs=docs, group_by="event_id").json()["buckets"][0]

    assert bucket["groups"] == {"E1": 1, "other": 4}
    assert sum(bucket["groups"].values()) == bucket["total"] == 5


def test_US_9_T_1_when_no_line_has_a_value_everything_is_other(api) -> None:
    docs = rows(0, "A", None, 3)

    bucket = get(api, docs=docs, group_by="event_id").json()["buckets"][0]

    assert bucket["groups"] == {"other": 3}


# 7: empty groups and a zero other are left out


def test_US_9_T_1_empty_groups_and_a_zero_other_are_left_out(api) -> None:
    buckets = get(api, group_by="component").json()["buckets"]

    assert buckets[0]["groups"] == {"A": 5, "B": 3}  # no C, D and no "other": 0
    assert buckets[1]["groups"] == {}  # a bucket with no lines
    assert "other" not in buckets[0]["groups"] and "C" not in buckets[0]["groups"]


# 8: the top-groups query


def test_US_9_T_1_the_top_groups_query_is_scoped_and_filtered_like_the_line_histogram() -> None:
    filters = LogFilters(q="timeout", level=("WARN",), start=T0, end=T0 + timedelta(hours=1),
                         block_ids=("blk_1",))

    top = build_top_groups_query(FILE_ID, filters, "event_id")
    lines = build_histogram_query(FILE_ID, filters, "5m")

    assert top["query"] == lines["query"]  # same file scope, filters and timestamp rule
    assert top["size"] == 0
    assert top["aggs"]["groups"]["terms"]["field"] == "event_id"
    text = json.dumps(top["query"])
    for expected in (FILE_ID, "timeout", "WARN", "blk_1", "timestamp"):
        assert expected in text


def test_US_9_T_1_the_line_histogram_counts_only_the_top_groups_and_keeps_its_interval(api) -> None:
    get(api, group_by="component", interval="5m")

    sim = api[1][-1]
    top = next(body for kind, _, body, _ in sim.requests if kind == "top")
    lines = next(body for kind, _, body, _ in sim.requests if kind == "lines")
    spec = lines["aggs"]["buckets"]["date_histogram"]
    assert (spec["fixed_interval"], spec["format"]) == ("5m", BUCKET_FORMAT)
    assert lines["aggs"]["buckets"]["aggs"]["groups"]["terms"]["include"] == ["A", "C", "B", "D"]
    assert top["aggs"]["groups"]["terms"]["field"] == "component"


def test_US_9_T_1_parse_top_groups_returns_values_in_rank_order() -> None:
    response = {"aggregations": {"groups": {"doc_count_error_upper_bound": 0, "buckets": [
        {"key": "x", "doc_count": 9}, {"key": "y", "doc_count": 4}]}}}

    assert parse_top_groups(response) == ["x", "y"]


# 9: bad values


@pytest.mark.parametrize("value", ["Component", "EVENT_ID", "levels", "", " ", "host", "component,level"])
def test_US_9_T_1_an_invalid_group_by_is_a_400_before_any_search(api, value: str) -> None:
    response = get(api, group_by=value)

    assert response.status_code == 400
    assert response.json() == {"detail": ERROR}
    assert api[1][-1].requests == []


@pytest.mark.parametrize(
    "value,expected",
    [(None, None), ("level", None), ("component", "component"), ("event_id", "event_id")],
)
def test_US_9_T_1_parse_group_by_accepts_exactly_the_documented_values(value, expected) -> None:
    assert parse_group_by(value) == expected
    with pytest.raises(ValueError, match=ERROR):
        parse_group_by("Level")


# 10: no matching lines


@pytest.mark.parametrize("group_by", ["component", "event_id"])
def test_US_9_T_1_no_matching_lines_gives_no_buckets_and_echoes_group_by(
    api, group_by: str
) -> None:
    response = get(api, docs=[], group_by=group_by)

    assert response.status_code == 200
    assert response.json() == {"interval": "1m", "group_by": group_by, "buckets": []}
    assert api[1][-1].kinds() == ["range"]  # nothing else was searched


# 11: failures


@pytest.mark.parametrize(
    "fail",
    [
        {"top": {"timed_out": True}},
        {"top": {"_shards": {"total": 2, "successful": 1, "failed": 1}}},
        {"lines": {"timed_out": True}},
        {"top": SearchConnectionError("N/A", "down", Exception("down"))},
    ],
)
def test_US_9_T_1_a_failed_or_partial_search_is_a_500_and_no_histogram(api, fail) -> None:
    response = get(api, group_by="component", fail=fail)

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


def test_US_9_T_1_a_top_groups_result_that_is_not_exact_is_a_500(api) -> None:
    inexact = {"aggregations": {"groups": {"doc_count_error_upper_bound": 7, "buckets": []}}}

    response = get(api, group_by="component", fail={"top": inexact})

    assert response.status_code == 500


def test_US_9_T_1_the_top_groups_search_disallows_partial_results(api) -> None:
    get(api, group_by="component")

    partial = [flag for kind, _, _, flag in api[1][-1].requests if kind == "top"]
    assert partial == [False]


# 12: everything else is unchanged


def test_US_9_T_1_flagged_start_total_and_the_interval_choice_are_unchanged(api) -> None:
    body = get(api, group_by="component").json()

    assert body["interval"] == "1m"
    assert [b["start"] for b in body["buckets"]] == [
        "2008-11-09T20:30:00", "2008-11-09T20:31:00", "2008-11-09T20:32:00",
    ]
    assert [b["total"] for b in body["buckets"]] == [8, 0, 7]
    assert all(b["flagged"] == 0 for b in body["buckets"])


def test_US_9_T_1_a_bad_interval_is_still_a_400_with_group_by(api) -> None:
    response = get(api, group_by="component", interval="2m")

    assert response.status_code == 400
    assert response.json() == {"detail": INTERVAL_ERROR}
    assert api[1][-1].requests == []
