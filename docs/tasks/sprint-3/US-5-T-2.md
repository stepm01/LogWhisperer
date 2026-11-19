---
id: US-5-T-2
story: US-5
sprint: 3
assignee: Gantamir
estimate_hours: 3
---

# Record when each flagged block happened and return it from GET /api/anomalies

## Description
Serves US-5 (see errors and anomalies over time; GitHub #5, task #98). The timeline chart (US-5-T-3, Austin) needs to place each unusual block in time, but the `anomalies` index stores only line numbers. This slice adds the times of a block's first and last lines to the stored documents and to `GET /api/anomalies`.

**Timing, stated openly:** this task file was written on 2026-11-18, after Sprint 3 ended (Nov 15), and is submitted late for Sprint 3. Our team adopted the course task workflow only this week.

Out of scope: the `flagged` count per bucket on the histogram (it extends `GET /api/logs/histogram` from US-5-T-1, which is not merged yet; a follow-up task), the timeline chart and the drag-to-filter (US-5-T-3 and US-5-T-4), and backfilling documents written before this change (re-upload the file).

## Specs
- **`BlockResult`** (`backend/app/anomaly/scoring.py`) gains `first_timestamp: datetime | None` and `last_timestamp: datetime | None`: the `timestamp` of the block's lowest-`line_no` line and highest-`line_no` line **that has a timestamp**. A line without a timestamp is skipped, so a block's first line being unparsed does not hide the block's start time. A block with no timestamped line gets `None` for both.
- **`score_blocks(lines, model)`** fills them from the `ParsedLine.timestamp` values it already receives.
- **`index_anomalies`** (`backend/app/anomaly/storage.py`) writes both fields as ISO 8601 UTC strings, or leaves them out when `None`. The `anomalies` index mapping gains `first_timestamp` and `last_timestamp` as `date`. For an index that already exists, the indexer adds the two mappings before bulk indexing, as the `logs` indexer does for `event_id`.
- **`read_anomalies`** (`backend/app/search/anomalies.py`) returns the two fields in each item, and `ITEM_FIELDS` includes them.
- **`GET /api/anomalies`** items (`AnomalyBlock` in `backend/app/api/anomalies.py`) gain `first_timestamp` and `last_timestamp`: ISO 8601 strings, or `null` when the block has none or the document was written before this change. All other fields, ordering and pagination stay as they are.
- **Edge cases:** a block with one timestamped line has equal first and last timestamps. A line naming several blocks counts for each of them.

## Requirements
- **Depends on #117** (the `anomalies` index and `BlockResult` only exist once it is merged). Start the branch from a `main` that includes it.
- Existing `anomalies` fields, document IDs (`"{file_id}:{block_id}"`) and the upload response stay unchanged. Old documents without the new fields must still be read without an error.
- Update the `anomalies` mapping, the `/api/anomalies` item shape and the `BlockResult` description in `AGENTS.md` in the same pull request, and add the two fields to the frontend's `AnomalyBlock` type in `frontend/src/api.ts` as optional (`string | null`).
- No new dependencies. Tests use fakes and a mocked OpenSearch transport: no OpenSearch in CI. Existing tests keep passing.

## Acceptance criteria
1. `score_blocks` sets `first_timestamp` and `last_timestamp` to the timestamps of a block's lowest-`line_no` and highest-`line_no` timestamped lines, even when the input lines are out of order.
2. A block whose first line has no timestamp still gets the timestamp of its first timestamped line.
3. A block with no timestamped lines gets `None` for both fields, and a block with one timestamped line gets equal values.
4. When `index_anomalies` creates the index, the mapping has `date` fields `first_timestamp` and `last_timestamp`.
5. When the index already exists, `index_anomalies` adds the two mappings before bulk indexing.
6. `index_anomalies` writes the timestamps as ISO 8601 UTC strings and leaves a field out when its value is `None`.
7. `read_anomalies` returns both fields for each stored block.
8. `GET /api/anomalies` returns both fields as ISO 8601 strings, and `null` for a stored document that has none.
9. The ordering, pagination, `flagged_only` filter and the other item fields of `GET /api/anomalies` are unchanged.
