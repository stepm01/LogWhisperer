---
id: US-5-T-6
story: US-5
sprint: 4
assignee: Gantamir
estimate_hours: 3
---

# Return the number of flagged blocks in each bucket of GET /api/logs/histogram

## Description
Serves US-5 (see errors and anomalies over time; GitHub #5, task #143). The timeline chart (US-5-T-3, #165) draws a marker where flagged blocks started, but `GET /api/logs/histogram` only counts log lines, so the chart shows "Anomaly markers unavailable". This slice adds a `flagged` count to every bucket, using the `first_timestamp` that US-5-T-2 stored on each block in the `anomalies` index.

Out of scope: the timeline chart and its markers (US-5-T-3), dragging on the timeline (US-5-T-4), the frontend `HistogramBucket` type, adding buckets or extending the time range for anomalies, and backfilling blocks stored before US-5-T-2 (re-upload the file).

## Specs
- **`GET /api/logs/histogram`** (`backend/app/api/histogram.py`): every bucket gains `"flagged": <int>` next to `start`, `total` and `levels`. It is the number of blocks of this file with `flagged: true` in the `anomalies` index whose `first_timestamp` falls in the bucket. `start`, `total`, `levels`, the interval choice and the existing errors are unchanged.
- **Same buckets as the lines:** `flagged` is added only to the buckets the line histogram returns. It uses the same `interval` and the same UTC-aligned boundaries. A flagged block outside those buckets is not shown, and no bucket is added for it. When no lines match, `buckets` is `[]`.
- **Which filters apply:** `start` and `end` (inclusive, on `first_timestamp`) and `interval` affect `flagged`. `q`, `level` and `block_id` do not, because blocks have no message or level. A bucket with `total: 0` can therefore have `flagged` above 0.
- **Always present:** `flagged` is a non-negative integer on every bucket, `0` when no flagged block started there. A block with no `first_timestamp` is not counted.
- **Missing index:** if the `anomalies` index does not exist, every returned bucket gets `flagged: 0` and the response is `200`.
- **Failures:** a search error, a timed-out or partial anomalies result raises and returns `500 {"detail": "Internal Server Error"}`, never a histogram without `flagged`.
- **In `backend/app/search/histogram.py`:**
  - `build_flagged_query(file_id: str, filters: LogFilters, interval: str) -> dict` is pure. It scopes to the file and `flagged: true`, applies `filters.start` and `filters.end` to `first_timestamp`, and runs a `date_histogram` on `first_timestamp` with the same `fixed_interval` and `BUCKET_FORMAT` as the lines.
  - `parse_flagged(response: dict) -> dict[str, int]` maps bucket `start` to count.
  - `read_histogram_with` runs the anomalies search only when the line histogram has buckets, and fills each bucket.
- **In `backend/app/api/histogram.py`:** `HistogramBucket` gains `flagged: int`.

## Requirements
- Reuse `LogFilters`, `BUCKET_FORMAT`, the `INTERVALS` and the existing `_search` check for partial results. Do not change the `anomalies` index or `GET /api/anomalies`.
- Update the `GET /api/logs/histogram` section of `AGENTS.md` in the same pull request: the example bucket, the filter rule, the zero-line case and the missing-index case.
- The frontend is not changed in this task: `HistogramBucket.flagged` stays optional in `frontend/src/api.ts` until the timeline owner tightens it.
- No new dependencies. Tests use fakes and a mocked OpenSearch transport: no OpenSearch in CI. Existing tests keep passing.

## Acceptance criteria
1. Each returned bucket has an integer `flagged` equal to the count the anomalies aggregation gives for that bucket's `start`.
2. A returned bucket with no flagged blocks gets `flagged: 0`.
3. A bucket with `total: 0` can have `flagged` above 0, and `q`, `level` and `block_id` do not change any `flagged` value.
4. The flagged query is scoped to the file and to `flagged: true`, uses the same interval and bucket format as the line query, and applies `start` and `end` to `first_timestamp`.
5. An anomaly bucket outside the returned line buckets adds no bucket and changes no count.
6. When there are no line buckets, the response is `buckets: []` and the anomalies index is not searched.
7. When the `anomalies` index is missing, the response is `200` and every returned bucket has `flagged: 0`.
8. A search failure, or a timed-out or partial anomalies result, returns `500` with no partial histogram.
9. `start`, `total`, `levels`, the interval choice and the existing error responses are unchanged.
