"""Server-side guardrails for OpenSearch queries written by the language model.

The model only proposes a query. Before it runs, ``guard_query`` checks it
against allowlists and returns a new request body that the app controls:

- only the top-level keys ``query``, ``aggs``, ``size`` and ``sort``;
- only known-safe query and aggregation types, on fields from the ``logs``
  mapping (so no made-up fields and no ``terms`` lookups into other indices);
- no scripts anywhere;
- the app's own ``file_id`` filter, ANDed with the model's query, which may
  not mention ``file_id`` itself;
- ``size`` capped at ``MAX_SIZE``, exact hit counts and a search timeout.

Anything else raises ``UnsafeQueryError`` with a reason a person can read.
"""

from typing import Any

from app.search.mapping import INDEX_BODY

MAX_SIZE = 200
DEFAULT_SIZE = 20
MAX_TERMS_SIZE = 50
MAX_AGG_DEPTH = 2
SEARCH_TIMEOUT = "10s"

FIELDS = frozenset(INDEX_BODY["mappings"]["properties"])
TEXT_FIELDS = frozenset(
    name
    for name, spec in INDEX_BODY["mappings"]["properties"].items()
    if spec["type"] == "text"
)
TOP_LEVEL_KEYS = frozenset({"query", "aggs", "size", "sort"})
BOOL_KEYS = frozenset({"must", "filter", "should", "must_not", "minimum_should_match"})
# Queries whose parameters are keyed by a single field name, e.g. {"term": {"level": "WARN"}}.
FIELD_QUERIES = frozenset({"match", "match_phrase", "term", "terms", "range", "prefix"})
QUERY_TYPES = FIELD_QUERIES | {"bool", "multi_match", "exists", "match_all"}
AGG_TYPES = frozenset(
    {
        "terms",
        "date_histogram",
        "histogram",
        "min",
        "max",
        "avg",
        "sum",
        "value_count",
        "cardinality",
    }
)


class UnsafeQueryError(ValueError):
    """The model's query broke a guardrail; the message says which."""


def guard_query(raw: Any, file_id: str) -> dict[str, Any]:
    """Check a model-written query and return the body the app will run.

    ``raw`` is the parsed JSON the model wrote. The result always filters on
    ``file_id``; the model's query, aggregations and sort are kept as written
    once they pass the checks, and ``size`` is capped.
    """
    if not isinstance(raw, dict):
        raise UnsafeQueryError("The query must be a JSON object.")
    unknown = set(raw) - TOP_LEVEL_KEYS
    if unknown:
        raise UnsafeQueryError(
            f"Only query, aggs, size and sort are allowed, not {', '.join(sorted(unknown))}."
        )
    _reject_scripts(raw)

    inner = raw.get("query")
    if inner is not None:
        _check_query(inner)
    clauses: dict[str, Any] = {"filter": [{"term": {"file_id": file_id}}]}
    if inner:
        clauses["must"] = [inner]

    body: dict[str, Any] = {
        "query": {"bool": clauses},
        "size": min(_size(raw.get("size", DEFAULT_SIZE), "size"), MAX_SIZE),
        "track_total_hits": True,
        "timeout": SEARCH_TIMEOUT,
    }
    if raw.get("aggs") is not None:
        _check_aggs(raw["aggs"], depth=1)
        body["aggs"] = raw["aggs"]
    if raw.get("sort") is not None:
        body["sort"] = _check_sort(raw["sort"])
    return body


def _reject_scripts(value: Any) -> None:
    """Reject any key that mentions a script, at any depth (script, script_score, ...)."""
    if isinstance(value, dict):
        for key, child in value.items():
            if "script" in str(key).lower():
                raise UnsafeQueryError("Scripts are not allowed in queries.")
            _reject_scripts(child)
    elif isinstance(value, list):
        for child in value:
            _reject_scripts(child)


def _check_field(name: Any) -> None:
    if name == "file_id":
        raise UnsafeQueryError("The query must not use file_id; the app adds it.")
    if not isinstance(name, str) or name not in FIELDS:
        raise UnsafeQueryError(f"Unknown field {name!r}.")


def _size(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise UnsafeQueryError(f"{name} must be a whole number of 0 or more.")
    return value


def _single_key(value: Any, what: str) -> tuple[str, Any]:
    if not isinstance(value, dict) or len(value) != 1:
        raise UnsafeQueryError(f"Each {what} must be an object with exactly one key.")
    return next(iter(value.items()))


def _check_query(query: Any) -> None:
    kind, params = _single_key(query, "query clause")
    if kind not in QUERY_TYPES:
        raise UnsafeQueryError(f"Query type {kind!r} is not allowed.")
    if not isinstance(params, dict):
        raise UnsafeQueryError(f"The {kind} query needs an object of parameters.")

    if kind == "bool":
        unknown = set(params) - BOOL_KEYS
        if unknown:
            raise UnsafeQueryError(
                f"bool does not allow {', '.join(sorted(map(str, unknown)))}."
            )
        for occur in BOOL_KEYS - {"minimum_should_match"}:
            clauses = params.get(occur, [])
            for clause in clauses if isinstance(clauses, list) else [clauses]:
                _check_query(clause)
    elif kind == "exists":
        _check_field(params.get("field"))
    elif kind == "multi_match":
        fields = params.get("fields")
        if not isinstance(fields, list) or not fields:
            raise UnsafeQueryError("multi_match needs a list of fields.")
        for field in fields:
            _check_field(field.split("^")[0] if isinstance(field, str) else field)
    elif kind in FIELD_QUERIES:
        field, value = _single_key(params, f"{kind} query")
        _check_field(field)
        if kind == "terms" and not isinstance(value, list):
            raise UnsafeQueryError("terms needs a list of values.")


def _check_aggs(aggs: Any, depth: int) -> None:
    if depth > MAX_AGG_DEPTH:
        raise UnsafeQueryError(
            f"Aggregations can be nested at most {MAX_AGG_DEPTH} levels deep."
        )
    if not isinstance(aggs, dict) or not aggs:
        raise UnsafeQueryError("aggs must be an object of named aggregations.")
    for name, agg in aggs.items():
        if not isinstance(agg, dict):
            raise UnsafeQueryError(f"Aggregation {name!r} must be an object.")
        kind, params = _single_key(
            {key: value for key, value in agg.items() if key != "aggs"},
            f"aggregation ({name!r})",
        )
        if kind not in AGG_TYPES:
            raise UnsafeQueryError(f"Aggregation type {kind!r} is not allowed.")
        if not isinstance(params, dict):
            raise UnsafeQueryError(
                f"Aggregation {name!r} needs an object of parameters."
            )
        _check_field(params.get("field"))
        if kind == "terms" and "size" in params:
            params["size"] = min(_size(params["size"], "terms size"), MAX_TERMS_SIZE)
        if "aggs" in agg:
            _check_aggs(agg["aggs"], depth + 1)


def _check_sort(sort: Any) -> list[Any]:
    items = sort if isinstance(sort, list) else [sort]
    for item in items:
        if isinstance(item, str):
            field, order = item, "asc"
        else:
            field, order = _single_key(item, "sort entry")
            if isinstance(order, dict):
                if set(order) - {"order"}:
                    raise UnsafeQueryError("A sort entry may only set order.")
                order = order.get("order", "asc")
        if field != "_score":
            _check_field(field)
            if field in TEXT_FIELDS:
                raise UnsafeQueryError(f"Can't sort by the text field {field!r}.")
        if order not in ("asc", "desc"):
            raise UnsafeQueryError("Sort order must be asc or desc.")
    return items
