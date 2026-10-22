"""Index real HDFS lines and verify four OpenSearch experiments against Python counts.

Run from the repo root with PYTHONPATH=backend; see README.md for setup.
This is spike code, not the production indexing or query interface.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from datetime import timedelta
from importlib.metadata import version
from itertools import islice
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from app.models import LogLine
from app.parsing import parse_line
from opensearchpy import OpenSearch, helpers

DEFAULT_SAMPLE = Path(__file__).resolve().parents[2] / "data/samples/hdfs_100k.log"
INDEX = "logs"
MAPPING = {
    "properties": {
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
}


def read_lines(path: Path, limit: int, file_id: str) -> list[LogLine]:
    """Reuse the team's parser, retaining malformed and blank lines in place."""
    if limit < 1:
        raise ValueError("limit must be at least 1")
    with path.open(encoding="utf-8", newline="") as source:
        return [
            LogLine(file_id=file_id, **parse_line(raw, line_no).model_dump())
            for line_no, raw in enumerate(islice(source, limit), start=1)
        ]


def build_queries(file_id: str, start: str, end: str) -> dict[str, dict[str, Any]]:
    """Build fixed, file-scoped spike experiments without making network calls."""
    clauses = {
        "all": {},
        "keyword": {
            "must": [
                {"multi_match": {"query": "Receiving", "fields": ["message", "raw"]}}
            ]
        },
        "level": {"filter": [{"term": {"level": "WARN"}}]},
        "time_range": {
            "filter": [{"range": {"timestamp": {"gte": start, "lte": end}}}]
        },
        "errors_per_minute": {"filter": [{"term": {"level": "ERROR"}}]},
    }
    queries = {}
    for name, clause in clauses.items():
        query = {
            "size": 5,
            "track_total_hits": True,
            "sort": [{"line_no": "asc"}],
            "query": {
                "bool": {
                    **clause,
                    "filter": [
                        {"term": {"file_id": file_id}},
                        *clause.get("filter", []),
                    ],
                }
            },
        }
        if name == "errors_per_minute":
            query["size"] = 0
            query["aggs"] = {
                "errors_per_minute": {
                    "date_histogram": {
                        "field": "timestamp",
                        "fixed_interval": "1m",
                        "time_zone": "UTC",
                        "min_doc_count": 1,
                    }
                }
            }
        queries[name] = query
    return queries


def run_experiment(path: Path, limit: int, url: str) -> dict[str, Any]:
    """Bulk index a new file ID and fail if search results differ from local data."""
    file_id = uuid4().hex
    lines = read_lines(path, limit, file_id)
    timestamps = [line.timestamp for line in lines if line.timestamp is not None]
    if not timestamps:
        raise ValueError("Input must contain at least one valid HDFS timestamp.")
    start = min(timestamps)
    end = start + timedelta(minutes=1)
    expected = {
        "all": lines,
        "keyword": [
            line for line in lines if re.search(r"\breceiving\b", line.raw, re.I)
        ],
        "level": [line for line in lines if line.level == "WARN"],
        "time_range": [
            line
            for line in lines
            if line.timestamp is not None and start <= line.timestamp <= end
        ],
        "errors_per_minute": [line for line in lines if line.level == "ERROR"],
    }
    expected_buckets = Counter(
        line.timestamp.replace(second=0, microsecond=0).isoformat(
            timespec="milliseconds"
        )
        + "Z"
        for line in expected["errors_per_minute"]
        if line.timestamp is not None
    )
    client = OpenSearch(hosts=[url], timeout=60)
    try:
        server_version = client.info()["version"]["number"]
        if not server_version.startswith("2."):
            raise ValueError(
                f"This spike requires OpenSearch 2.x, got {server_version}."
            )
        if not client.indices.exists(index=INDEX):
            client.indices.create(
                index=INDEX,
                body={
                    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
                    "mappings": MAPPING,
                },
            )
        actual_mapping = client.indices.get_mapping(index=INDEX)[INDEX]["mappings"]
        if actual_mapping != MAPPING:
            raise ValueError(
                "Existing logs mapping differs from AGENTS.md; use the spike cluster."
            )

        started = perf_counter()
        indexed, errors = helpers.bulk(
            client,
            (
                {
                    "_index": INDEX,
                    "_id": f"{file_id}:{line.line_no}",
                    "_source": line.model_dump(mode="json"),
                }
                for line in lines
            ),
            chunk_size=2000,
            refresh=False,
        )
        if errors or indexed != len(lines):
            raise RuntimeError(
                f"Bulk indexing incomplete: {indexed}/{len(lines)} lines."
            )
        bulk_seconds = perf_counter() - started
        # Refresh once after all batches so queries immediately see every document.
        client.indices.refresh(index=INDEX)
        indexing_seconds = perf_counter() - started

        results = {}
        queries = build_queries(file_id, start.isoformat(), end.isoformat())
        for name, body in queries.items():
            response = client.search(index=INDEX, body=body)
            if response.get("timed_out") or response["_shards"]["failed"]:
                raise RuntimeError(f"Incomplete search response for {name}.")
            total = response["hits"]["total"]
            if total != {"value": len(expected[name]), "relation": "eq"}:
                raise RuntimeError(
                    f"{name}: expected {len(expected[name])} hits, got {total}."
                )
            hits = response["hits"]["hits"]
            expected_hits = expected[name][: body["size"]]
            if [hit["_source"] for hit in hits] != [
                line.model_dump(mode="json") for line in expected_hits
            ] or [hit["_id"] for hit in hits] != [
                f"{file_id}:{line.line_no}" for line in expected_hits
            ]:
                raise RuntimeError(
                    f"{name}: returned documents or ordering differ from input."
                )
            results[name] = {
                "total": total["value"],
                "sample_line_nos": [hit["_source"]["line_no"] for hit in hits],
                "took_ms": response["took"],
                "verified": True,
                "request": body,
            }
            if name == "errors_per_minute":
                buckets = response["aggregations"][name]["buckets"]
                actual_buckets = {
                    bucket["key_as_string"]: bucket["doc_count"] for bucket in buckets
                }
                if actual_buckets != dict(expected_buckets):
                    raise RuntimeError(
                        f"Histogram differs: {actual_buckets} != {expected_buckets}."
                    )
                results[name]["buckets"] = buckets

        return {
            "input": str(path.resolve()),
            "opensearch_version": server_version,
            "opensearch_py_version": version("opensearch-py"),
            "file_id": file_id,
            "lines_indexed": indexed,
            "lines_parsed": sum(line.parsed for line in lines),
            "levels": dict(Counter(line.level for line in lines)),
            "timestamp_start": min(timestamps).isoformat(),
            "timestamp_end": max(timestamps).isoformat(),
            "bulk_seconds": round(bulk_seconds, 3),
            "indexing_and_refresh_seconds": round(indexing_seconds, 3),
            "queries": results,
        }
    finally:
        client.close()


def main() -> None:
    """Parse options and print measured results and requests as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument(
        "--url", default=os.environ.get("OPENSEARCH_URL", "http://localhost:9200")
    )
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    print(json.dumps(run_experiment(args.input, args.limit, args.url), indent=2))


if __name__ == "__main__":
    main()
