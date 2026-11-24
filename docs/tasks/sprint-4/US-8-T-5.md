---
id: US-8-T-5
story: US-8
sprint: 4
assignee: Stanley Shen
estimate_hours: 2
---

# Show a BGL file's own levels and unit names on the log screens

## Description
Serves US-8 (detect anomalies in a second log format; GitHub #8, task #146).
Story 8 says the UI must work for BGL without a separate screen, but the
frontend assumes HDFS in four places: the level filter offers only `INFO`,
`WARN` and `ERROR`; the timeline charts only `WARN` and `ERROR`; the log table
colours only those levels; and the anomaly panel says "Each HDFS block is
scored" and drops any unit ID that isn't `blk_…` from the URL. A BGL upload
therefore cannot be filtered by its own levels (`WARNING`, `SEVERE`, `FATAL`,
`FAILURE`) and loses its selected node on reload.

This slice makes those screens follow the file's format: the `format` field the
upload response already carries (#141), falling back to the scored unit IDs
after a reload, when that response is gone.

**Correction made on 2026-11-23, before any code was written.** This file first
said the levels would come from one unfiltered histogram request per file. PR
#165 (US-5-T-3, merged 21 November) guarantees that this page never sends an
unfiltered histogram, because that would show every line while the view is
filtered to flagged blocks. The original approach would have broken that merged
guarantee and the five tests covering it. The `format` field is the contract
field added for this purpose and needs no request at all. The specs and
acceptance criteria 1, 5, 6 and 7 below were rewritten to match; nothing else
changed, the `US-8-T-5-base` commit and tag are untouched, and no
implementation existed when this correction was made.

Out of scope:
- parsing BGL (#141), event IDs (#142), training (#144) and scoring BGL
  uploads (#145), all backend;
- any new screen, route or endpoint;
- the hand check against a real `bgl_demo.log`, which needs #145. #146 stays
  open for it.

## Specs
- **New module `frontend/src/levels.ts`:**
  - `ALL_LEVELS`: the levels in AGENTS.md's two format sections, in severity
    order — `INFO`, `WARNING`, `WARN`, `SEVERE`, `ERROR`, `FATAL`, `FAILURE`.
  - `severityOf(level)` → `'info' | 'warn' | 'error'`: `WARN` and `WARNING` are
    `warn`; `SEVERE`, `ERROR`, `FATAL` and `FAILURE` are `error`; anything else,
    including `null`, is `info`.
  - `levelsForFormat(format)`: the levels that format can produce, in severity
    order — `INFO`, `WARN`, `ERROR` for `hdfs`, and `INFO`, `WARNING`,
    `SEVERE`, `ERROR`, `FATAL`, `FAILURE` for `bgl`. An unknown format gets the
    HDFS levels, so nothing changes when the format isn't known.
  - `formatOf(reported, unitIds)`: `reported` when the upload said `hdfs` or
    `bgl`, otherwise `unitKindOf(unitIds)`.
  - `chartSeries(levels)`: the series for the timeline — always `Total`, then at
    most two level series, the most severe present in the `warn` group and in
    the `error` group. An HDFS file keeps `Total`, `WARN`, `ERROR`.
  - `unitKindOf(ids)` → `'hdfs' | 'bgl' | 'unknown'`: `hdfs` if every ID matches
    `blk_-?\d+`, `bgl` if every ID matches `bgl_node_…`, `unknown` if empty or
    mixed.
  - `unitNoun(kind)` → `'block'` for `hdfs` and `unknown`, `'node'` for `bgl`.
- **`frontend/src/logParams.ts`:**
  - `UNIT_ID` accepts `blk_-?\d+` and `bgl_node_[A-Z0-9][A-Z0-9:_-]{0,63}`, the
    pattern in AGENTS.md. `readParams` keeps a `block=` value matching either
    and drops anything else, as it does today.
  - `readParams` keeps any `level=` value in `ALL_LEVELS`, in that order,
    instead of only the three HDFS levels. `LEVELS` stays exported as the
    fallback list and still holds the three HDFS levels.
- **`FilterBar`** takes a `levels` prop, the levels to offer, and renders a
  checkbox for each in the given order. Without the prop it offers `LEVELS`,
  so the HDFS screens are unchanged. Toggling keeps the order of the offered
  list and never drops a selected level that the list doesn't contain.
- **`LogsPage`** takes the format from `formatOf(upload?.format, flagged unit
  IDs)` and passes `levelsForFormat(...)` to `FilterBar` and the timeline. It
  sends no request of its own for this: `upload.format` is already in history
  state and the flagged IDs are already fetched. An unknown format offers
  `LEVELS`.
- **`TimelineChart`** takes the same `levels` and draws `chartSeries(levels)`.
  Its tooltip names the drawn level series and their counts, not `WARN` and
  `ERROR` by name.
- **`LogTable`** colours a row's level by `severityOf`, so `WARNING` reads as a
  warning and `SEVERE`, `FATAL` and `FAILURE` read as errors.
- **`AnomalyPanel`** takes the unit kind from the IDs in the response it already
  has. Its heading is "Unusual blocks" or "Unusual nodes", its column header is
  "Block" or "Node", and its description says "Each HDFS block is scored" or
  "Each BGL node is scored". Its empty and cleared-filter messages use the same
  noun. An unknown kind keeps today's HDFS wording.

## Requirements
- Don't change the API contracts in AGENTS.md, the backend, or the shape of any
  request this page already makes beyond the one unfiltered histogram call.
- An HDFS file must look and behave exactly as it does today, including the
  levels offered, the timeline's two series and the panel's wording.
- No new dependencies. Tests are Vitest with mocked responses and need no
  backend, dataset or key.
- Every test name starts with `US-8-T-5`. Run `npm run lint`, `npm run build`
  and `npm test` from `frontend/`.

## Acceptance criteria
1. `levelsForFormat` returns the six BGL levels in severity order for `bgl`,
   and the three HDFS levels for `hdfs` and for an unknown format.
2. `severityOf` reads `WARNING` as a warning and `SEVERE`, `FATAL` and
   `FAILURE` as errors, and the log table gives those rows the warning and
   error styles.
3. `unitKindOf` tells `blk_…` from `bgl_node_…`, and returns `unknown` for an
   empty or mixed list.
4. The filter bar offers the levels it is given, in order, and offers the three
   HDFS levels when it is given none.
5. On a BGL upload the log page offers the BGL levels; on an HDFS upload it
   offers `INFO`, `WARN` and `ERROR`.
6. After a reload, when the upload response is gone, the page takes the format
   from the scored unit IDs and still offers the right levels.
7. The page sends no request of its own for the format, and an unknown format
   leaves the filter bar offering the three HDFS levels.
8. `readParams` keeps a `bgl_node_…` block and a BGL level from the URL, and
   still drops a value that is neither.
9. The timeline draws Total plus the most severe warning and error level the
   file has, and its tooltip names those series; an HDFS file still draws
   Total, `WARN` and `ERROR`.
10. The anomaly panel says "Unusual nodes", "Node" and "Each BGL node is
    scored" for BGL IDs, and keeps today's block wording for HDFS IDs.
