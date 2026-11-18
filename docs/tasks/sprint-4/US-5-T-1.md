---
id: US-5-T-1
story: US-5
sprint: 4
assignee: Stepan Muradkhanyan
estimate_hours: 4
---

# Count a file's log lines per time bucket through GET /api/logs/histogram

## Description
Serves US-5 (see errors and anomalies over time; GitHub #5, task #97). This slice adds a backend endpoint that returns, for one uploaded file, how many lines fall in each time bucket, broken down by level, with the same filters as `GET /api/logs`. The timeline chart (US-5-T-3) draws from it without loading every line.

Out of scope: flagged-anomaly counts per bucket (US-5-T-2), the chart and range selection (US-5-T-3, US-5-T-4), and the 1M-line speed check (US-5-T-5).

## Specs
- `GET /api/logs/histogram` takes `file_id` (required), an optional `interval`, and the same optional filters as `GET /api/logs`: `q`, repeatable `level`, `start`, `end` and repeatable `block_id`, with the same meaning.
- `200` response: `{"interval": "15m", "buckets": [{"start": "2008-11-09T20:30:00", "total": 812, "levels": {"INFO": 790, "WARN": 22}}]}`.
  - `buckets` are sorted by `start`, ascending. `start` is the bucket's UTC start time as an ISO 8601 date-time without a time zone, like `LogLine.timestamp`.
  - Buckets are aligned to the interval in UTC (a `15m` bucket starts at :00, :15, :30 or :45).
  - Every bucket between the first and the last matching line is present. A bucket with no lines has `"total": 0` and `"levels": {}`.
  - `total` equals the sum of the bucket's `levels` counts.
  - Lines without a timestamp (unparsed lines) are not counted.
- `interval` is one of `1m`, `5m`, `15m`, `1h`, `6h`, `1d`.
  - When it is given, the response uses it.
  - When it is omitted, the server picks the smallest interval that gives at most 200 buckets between the first and last matching line, falling back to `1d`. The new function `choose_interval(first: datetime, last: datetime) -> str` in `backend/app/search/histogram.py` makes that choice.
- A `file_id` with no matching lines returns `200 {"interval": "1m", "buckets": []}` (or the requested interval if one was given).
- Errors, in FastAPI's `{"detail": ...}` shape:
  - `400 {"detail": "interval must be one of 1m, 5m, 15m, 1h, 6h, 1d."}`
  - `400 {"detail": "start must be an ISO 8601 date-time."}` (same for `end`), as `GET /api/logs` returns
  - the same block-ID errors as `GET /api/logs`
- The OpenSearch request body is built by the new pure function `build_histogram_query(file_id: str, filters: LogFilters, interval: str) -> dict` in `backend/app/search/histogram.py`. It reuses `build_logs_query` from `app/search/queries.py`, so both endpoints filter identically, and adds a `date_histogram` on `timestamp` with a `terms` sub-aggregation on `level`.
- The endpoint lives in a new router, `backend/app/api/histogram.py`, included in `app/main.py`. It reads through a FastAPI dependency, `get_histogram_reader`, so tests swap in a fake.

## Requirements
- Don't change the `GET /api/logs` contract or `build_logs_query`'s behavior; existing tests must keep passing.
- Add the endpoint's contract to the HTTP API section of AGENTS.md in the same pull request.
- Tests run without OpenSearch or network access, like the rest of `backend/tests`.
- No new dependencies.
- Timestamps are UTC throughout.
- The demo sample (`data/samples/hdfs_demo.log`, 100,001 lines) answers in under a second locally. This is checked by hand and recorded in the pull request, not by a test.

## Acceptance criteria
1. For a file with matching lines, `GET /api/logs/histogram?file_id=<id>` returns `200` with an `interval` and `buckets` sorted by `start`, ascending, where each bucket's `total` equals the sum of its `levels` counts.
2. Empty buckets between the first and last matching line are returned with `"total": 0` and `"levels": {}`.
3. For the same `q`, `level`, `start`, `end` and `block_id` values, `build_histogram_query` filters exactly as `build_logs_query` does, and only lines with a timestamp are counted.
4. Without `interval`, `choose_interval` returns the smallest allowed interval that gives at most 200 buckets: 2 hours of logs gives `1m`, 39 hours gives `15m`, 30 days gives `6h`, and 60 days gives `1d`.
5. With `interval=1h`, the response's `interval` is `1h` and the query uses a 1-hour bucket.
6. `interval=2m` returns `400` with `{"detail": "interval must be one of 1m, 5m, 15m, 1h, 6h, 1d."}`.
7. A `start` that isn't an ISO 8601 date-time returns `400` with `{"detail": "start must be an ISO 8601 date-time."}`.
8. A `file_id` with no matching lines returns `200` with `"buckets": []`.
