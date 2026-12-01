---
id: US-5-T-3
story: US-5
sprint: 4
assignee: Austin Lien
estimate_hours: 5
---

# Show log activity and flagged blocks on a timeline

## Description
Serves US-5 (see errors and anomalies over time; GitHub #5, task #99).
Add a timeline above the log table so an engineer can see when warnings,
errors and unusual blocks occurred. This unfinished Sprint 3 task was moved
to Sprint 4 in #137. This specification is written on November 19, 2026,
before implementation, for Sprint 4; it does not retrofit an earlier PR.

Out of scope: drag-to-filter (#100), backend flagged-count aggregation (#143),
BGL parsing/matching, model selection, and release work. The marker UI uses
an explicit opt-in mock of #143's proposal until that contract is confirmed
and its endpoint merges. Real marker alignment on the demo sample remains a
handoff check before #99 can be considered complete.

## Specs
- Add `frontend/src/components/TimelineChart.tsx` to `LogsPage`, above the log
  table. Use plain responsive SVG with labeled total, WARN and ERROR series,
  distinct stroke patterns, UTC axis labels and a shared count axis starting
  at zero. An absent WARN/ERROR level counts as zero. Keep empty buckets,
  one-bucket and all-zero results visible without invalid geometry.
- `getHistogram` and the histogram types in `frontend/src/api.ts` read
  `GET /api/logs/histogram`. Pass the table's file, text, repeated levels,
  inclusive start/end and repeated block filters, but never page/page_size.
  Reuse `toLogsQuery` for time and block-filter semantics.
- The existing response is `{ interval, buckets: [{ start, total, levels }] }`.
  The frontend accepts optional `flagged` only for rollout compatibility;
  missing counts are unknown, not zero. #143 proposes a required nonnegative
  integer per bucket, counting flagged blocks by their first timestamp.
  No backend or AGENTS.md contract is changed by this task.
- On #143's proposed response, put a diamond and count at every bucket with
  `flagged > 0`, with a tooltip such as `3 flagged blocks`. Zero gets no marker.
  Marker position uses the bucket's time, even if `total` is zero. Each bucket
  has keyboard-focusable details with its UTC time, total, WARN, ERROR and
  available flagged count. Hover/focus shows the same details.
- Explain that proposed flagged counts are file-wide within the time range:
  text, level and block filters affect lines, not flagged counts. Blocks
  without timestamps cannot be placed. #143's exact behavior remains proposed
  until confirmed; do not derive counts from paginated anomalies or table rows.
- With missing `flagged`, still show real line activity, with the visible note
  `Anomaly markers unavailable`; show markers only for explicitly known
  positive counts. Never substitute sample data for a failed real request.
- Add `frontend/src/mocks/mockHistogram.ts` and an opt-in
  `VITE_MOCK_HISTOGRAM=true` flag, documented in `frontend/README.md` and
  `frontend/.env.example`. Label mock charts `Sample timeline data` and explain
  that sample counts are independent of the uploaded file. The default uses
  the real endpoint; the mock exercises gaps, warnings and flagged buckets.
- A new query shows loading instead of the previous query's chart. Abort
  superseded/unmounted requests and ignore late results. A failure has a local
  retry button and does not hide the table, filters, AskPanel or anomaly panel.
  Empty responses say `No timestamped lines match these filters.`
- Only-line-in-flagged-blocks mode shares the table's loading, failure, empty
  and 200-ID limit behavior; never request an unfiltered timeline while that
  mode's block IDs are unavailable. Pagination alone does not refetch it.
- Use existing theme variables in `frontend/src/index.css`. The chart fits at
  320px viewport width without adding horizontal page overflow. Keep all
  existing log browsing, filter, anomaly and cited-line navigation behavior.

## Requirements
- No new dependencies. Use React/TypeScript, SVG, Vitest, React Testing Library
  and jsdom already in the repository. Tests need no running backend,
  OpenSearch, dataset or model/API key.
- Keep the spec-only first commit and `US-5-T-3-base` immutable. Branch is
  `task/US-5-T-3`; only this task file changes within `docs/tasks/`.
- Tests live in `*.test.ts`/`*.test.tsx` and every new test name starts with
  `US-5-T-3`. Preserve the existing table/filter and AskPanel contracts.
- Run `npm test`, `npm run lint` and `npm run build` from `frontend/`.
- Leave the PR in draft pending #143's confirmed contract, real demo marker
  validation, teammate approval and passing CI. Do not close parent Story #5.

## Acceptance criteria
1. `TimelineChart` renders total, WARN and ERROR values in returned time order,
   with UTC labels, a zero baseline, and zeros for absent levels, including
   empty buckets, all-zero series and a single bucket.
2. Only explicitly positive flagged counts produce diamond markers and count
   labels at their bucket times, including an empty line bucket; zero produces
   no marker and missing counts display `Anomaly markers unavailable`.

   **Note added on 2026-11-30, after this task merged.** With US-9-T-2 (#186),
   a chart too crowded for each bucket's diamond and count, such as the 155
   buckets of `hdfs_demo.log` at 15 minutes, shows the same positive buckets
   as cells in a flagged strip, without count labels. Each cell still names
   its count for screen readers and on hover, and the count stays in the bucket
   details (criterion 3). Charts with room keep the diamonds and counts above.
   Zero still produces no marker, and missing counts still display
   `Anomaly markers unavailable`. Austin asked for this note in the #186
   review; the criterion above, its test and the `US-5-T-3-base` and
   `US-5-T-3-done` tags are unchanged.
3. A user can inspect every bucket by keyboard focus or pointer hover and see
   the same UTC time, total, WARN, ERROR and available flagged count. Series
   and anomaly labels distinguish the values without relying on color alone.
4. `getHistogram` sends the table's filters with inclusive minute bounds and
   repeated level/block parameters, omits pagination, and propagates aborts
   and server errors instead of returning sample data.
5. Changing file or filters replaces the chart, aborts obsolete requests and
   ignores their late successes or failures; changing only page/page size does
   not reload the histogram.
6. Loading, no matches and search failure have distinct visible states, and a
   local retry can recover without hiding the log table or question panel.
7. Flagged-only mode uses exactly the resolved block IDs; pending/failed,
   zero-block and over-200-block cases never fetch an unfiltered histogram.
8. The opt-in mock is visibly labeled, produces the proposed typed response,
   supports request cancellation, and is bypassed by the default real client.
9. At phone and desktop widths the SVG has responsive geometry, series use
   distinct stroke styles, and chart colors use the existing light/dark theme
   variables; a browser layout check confirms no added page overflow.
10. The timeline appears above the log table and responds to its active
    filters while the existing AskPanel, anomaly controls, pagination and
    cited-line navigation remain usable.
