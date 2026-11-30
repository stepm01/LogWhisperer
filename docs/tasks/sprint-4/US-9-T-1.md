---
id: US-9-T-1
story: US-9
sprint: 4
assignee: Gantamir
estimate_hours: 3
---

# Group the histogram's line counts by component or event ID with group_by

## Description
Serves US-9 (customize dashboard charts; GitHub #9, task #147). `GET /api/logs/histogram` counts the lines in each time bucket split by log level only. This slice adds an optional `group_by` parameter, so the same buckets can be split by component or by event ID, which lets a chart answer "which component produced this spike?". Each bucket lists the 10 largest groups of the whole range and adds up everything else as `other`.

Out of scope: any frontend change (the chart picker is US-9-T-2 and #149), remembering the user's choice (#149), more `group_by` fields than the three below, and the `flagged` count (US-5-T-6), which is unchanged.

## Specs
- **`GET /api/logs/histogram`** (`backend/app/api/histogram.py`) gains an optional `group_by`: `level` (default), `component` or `event_id`. All other parameters, filters and errors are unchanged.
- **Without `group_by`, or with `group_by=level`,** the response is exactly what it is today: `interval` and buckets with `start`, `total`, `levels` and `flagged`, and no `group_by` key.
- **With `group_by=component` or `group_by=event_id`:**
  - the response gains a top-level `"group_by"` with the value that was asked for;
  - each bucket has `groups` instead of `levels`: `{"dfs.DataNode": 700, "dfs.FSNamesystem": 100, "other": 12}`;
  - `start`, `total` and `flagged` are as today;
  - **the groups of a bucket always add up to its `total`.**
- **The 10 largest groups:** the groups listed are the 10 values with the most lines in the whole range that matches the filters, not per bucket. Ties are broken by value, ascending. A group with no lines in a bucket is left out of that bucket, and the same 10 are used for every bucket.
- **`other`** is each bucket's `total` minus its listed groups. It therefore also holds every line that has no value for the field, for example the lines with no `event_id` (unparsed messages and unmatched BGL messages), so the sum always matches. It is left out of a bucket when it is 0.
- **No lines** (an unknown file or no matches) returns `200` with `"buckets": []` and the requested `group_by`.
- **Invalid value:** `400 {"detail": "group_by must be one of level, component, event_id."}`. The check is case-sensitive, and an empty value is invalid.
- **Failures:** a search error, a timed-out or partial result, or a top-10 result that is not exact (`doc_count_error_upper_bound` above 0) returns `500 {"detail": "Internal Server Error"}`, never a histogram with missing counts.
- **In `backend/app/search/histogram.py`:**
  - `GROUP_LIMIT = 10`;
  - `parse_group_by(value: str | None) -> str | None` returns `None` for no value or `level`, the value for `component` and `event_id`, and raises `ValueError` with the message above otherwise;
  - `build_top_groups_query(file_id: str, filters: LogFilters, group_by: str) -> dict` is pure: the same filtered, timestamped query as the line histogram with a `terms` aggregation of size `GROUP_LIMIT`, ordered by count then value;
  - `parse_top_groups(response: dict) -> list[str]` returns the values in rank order;
  - `build_histogram_query` and `parse_histogram` take optional `group_by` and top-group arguments, and `read_histogram_with(client, file_id, filters, interval, group_by=None)` gains the same optional argument. With the defaults they behave as today.

## Requirements
- Existing histogram tests pass **unchanged**: the existing function signatures keep working with their current arguments, and the default response stays byte-for-byte as it is today.
- Reuse `LogFilters`, `INTERVALS`, `BUCKET_FORMAT` and the existing `_search` check for partial results. No new dependencies.
- Update the `GET /api/logs/histogram` section of `AGENTS.md` in the same pull request: the parameter, the `groups` shape, `other`, the top-10 rule, the lines without a value, and the new `400`.
- The frontend is not changed. `HistogramBucket` in `frontend/src/api.ts` still requires `levels`, which a `group_by=component` bucket does not have; the chart owner updates the type when the picker is built.
- Tests use a fake client and no OpenSearch, API key or model: CI stays offline.

## Acceptance criteria
1. Without `group_by`, and with `group_by=level`, the response is identical to today's, with `levels` and no `group_by` or `groups` key.
2. `group_by=component` returns `"group_by": "component"` and, in each bucket, `groups` with the line count per component, checked against a direct count of a fixed fixture.
3. `group_by=event_id` does the same for event IDs.
4. The groups of every bucket, including `other`, add up to the bucket's `total`.
5. At most the 10 largest groups of the whole range are listed, ties broken by value, and the rest are summed into `other`.
6. Lines with no value for the field are counted in `other`, so a bucket still adds up.
7. A group with no lines in a bucket is left out, and `other` is left out when it is 0.
8. The top-groups query is scoped to the file and applies the same filters and timestamp rule as the line histogram.
9. An invalid or empty `group_by`, or one with different letter case, returns `400` with "group_by must be one of level, component, event_id." before any search runs.
10. With no matching lines the response is `200` with `buckets: []` and the requested `group_by`.
11. A search error, a timed-out or partial result, or a top-10 result with a non-zero error bound returns `500` and no histogram.
12. `flagged`, `start`, `total`, the interval choice and the other histogram errors are unchanged.
