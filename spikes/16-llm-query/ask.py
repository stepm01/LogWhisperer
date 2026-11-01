"""Turn a plain-English question about one log file into an OpenSearch query with Claude.

The model only writes the query. The app adds the guard rails: every query is
scoped to one file_id, runs read-only against the `logs` index, always counts
hits exactly, and returns at most MAX_SIZE lines.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Literal

from pydantic import BaseModel

INDEX = "logs"
MAX_SIZE = 1000

# USD per million tokens (input, output), from Anthropic's price list on 2026-10-23.
# Claude Haiku 5.5's price applies to prompts up to 100K tokens; ours are ~1K.
PRICES = {
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

# The `logs` mapping exactly as in AGENTS.md.
MAPPING = {
    "file_id": {"type": "keyword"},
    "line_no": {"type": "integer"},
    "timestamp": {"type": "date"},
    "pid": {"type": "integer"},
    "level": {"type": "keyword"},
    "component": {"type": "keyword"},
    "message": {"type": "text"},
    "raw": {"type": "text"},
    "parsed": {"type": "boolean"},
    "block_ids": {"type": "keyword"},
}

SYSTEM = f"""You translate questions about a log file into OpenSearch queries.

The logs are Hadoop HDFS logs. Each original line looks like:
081109 203615 148 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_38865049064139660 terminating
(date yyMMdd, time HHmmss, pid, level, component, then the message).

Each line is one document in the OpenSearch index "{INDEX}" with this mapping:
{json.dumps(MAPPING, indent=2)}

Field notes:
- timestamp is UTC, stored like "2008-11-09T20:36:15". Questions about times of day mean UTC.
- level is uppercase: INFO, WARN or ERROR.
- component is the exact Java class, e.g. "dfs.DataNode$DataXceiver".
- block_ids holds every block ID in the line, e.g. "blk_-1608999687919862906".
- message is the free text after "component: ". Use it for full-text questions.

The app already limits every query to the current file, so never filter on file_id.

Return:
- answer_type: "count" if the question asks how many; "lines" if it asks to show or list log lines;
  "top_value" if it asks which value of a field is most common.
- query_json: a JSON object (as a string) that is a valid OpenSearch search request body.
  Use only these keys: "query", "aggs", "size", "sort", "_source".
  For "count", put the conditions in "query"; the app reads the total number of hits.
  For "lines", put the conditions in "query" and set "size" high enough to return every matching line.
  For "top_value", add a "terms" aggregation on the field, ordered by count; the app reads its first bucket.
- explanation: one short sentence saying what the query does."""


class GeneratedQuery(BaseModel):
    """What the model returns for one question."""

    answer_type: Literal["count", "lines", "top_value"]
    query_json: str
    explanation: str


@dataclass
class Attempt:
    """One question sent to one model, the query it wrote, and what it cost."""

    model: str
    question: str
    generated: GeneratedQuery | None
    error: str | None
    input_tokens: int
    output_tokens: int
    cost_usd: float
    seconds: float


def ask(client: Any, model: str, question: str, context: str) -> Attempt:
    """Ask ``model`` for a query. ``context`` describes the file, e.g. its time range."""
    started = perf_counter()
    response = client.messages.parse(
        model=model,
        max_tokens=4000,
        system=SYSTEM,
        messages=[{"role": "user", "content": f"{context}\n\nQuestion: {question}"}],
        output_format=GeneratedQuery,
    )
    seconds = perf_counter() - started

    usage = response.usage
    price_in, price_out = PRICES[model]
    cost = (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000

    generated, error = None, None
    if response.stop_reason == "refusal":
        error = "model refused"
    elif response.stop_reason == "max_tokens":
        error = "ran out of output tokens"
    else:
        generated = response.parsed_output

    return Attempt(
        model=model,
        question=question,
        generated=generated,
        error=error,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cost_usd=cost,
        seconds=seconds,
    )


def guarded_body(query_json: str, file_id: str) -> dict[str, Any]:
    """Parse the model's query and add the app's guard rails.

    Raises ValueError for anything that isn't a JSON object of allowed keys.
    """
    body = json.loads(query_json)
    if not isinstance(body, dict):
        raise ValueError("query_json is not a JSON object")  # noqa: TRY004 - one error type for every bad query
    unknown = set(body) - {"query", "aggs", "aggregations", "size", "sort", "_source"}
    if unknown:
        raise ValueError(f"query uses keys the app doesn't allow: {sorted(unknown)}")

    scope = {"term": {"file_id": file_id}}
    inner = body.get("query")
    body["query"] = {"bool": {"filter": [scope], **({"must": [inner]} if inner else {})}}
    body["track_total_hits"] = True
    body["size"] = min(int(body.get("size", 10)), MAX_SIZE)
    return body


def read_answer(answer_type: str, response: dict[str, Any]) -> Any:
    """Turn an OpenSearch response into the answer the app would show."""
    if answer_type == "count":
        return response["hits"]["total"]["value"]
    if answer_type == "lines":
        # _id is "{file_id}:{line_no}" (AGENTS.md), so this works whatever _source the model chose.
        return sorted(int(hit["_id"].rsplit(":", 1)[1]) for hit in response["hits"]["hits"])
    for aggregation in response.get("aggregations", {}).values():
        buckets = aggregation.get("buckets")
        if buckets:
            return buckets[0]["key"]
    return None
