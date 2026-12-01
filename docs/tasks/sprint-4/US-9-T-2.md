---
id: US-9-T-2
story: US-9
sprint: 4
assignee: Stepan Muradkhanyan
estimate_hours: 3
---

# Choose the timeline's bucket size and draw it as lines or bars

## Description
Serves US-9 (customize dashboard charts; GitHub #9, task #148). This slice
delivers two of Story 9's four acceptance criteria: "I can pick line or bar
chart" and "I can pick the time bucket size". Both need only the frontend,
because `GET /api/logs/histogram` already accepts `interval`.

Out of scope (Product Owner, 2026-11-25, recorded on #137; back to the
backlog):
- "group by field", which needs backend work (#147);
- keeping choices across reloads and files (#149).

## Specs
- **Controls in the "Activity over time" header** (`LogTimeline`), each with a
  visible label and usable with the keyboard:
  - **Bucket size**, a `<select>`: Auto (the default; the server picks), 1
    minute, 5 minutes, 15 minutes, 1 hour, 6 hours, 1 day.
  - **Chart**, a `<select>`: Lines (the default) or Bars.
- **Bucket size:**
  - Auto sends no `interval`, exactly as today. Any other choice sends
    `interval` with the matching value (`1m`, `5m`, `15m`, `1h`, `6h`, `1d`) to
    `getHistogram`.
  - Changing it starts a new request, using the existing loading, error, retry
    and stale-result handling. The header's "Per …" label shows the interval
    the server returned.
- **Chart type:**
  - Bars draws, for every bucket, one bar per series (Total, WARN, ERROR) from
    the zero line to its count, centered on the bucket's position, in the
    series' color.
  - Lines draws exactly today's chart.
  - Switching makes no request.
- **What stays:** both settings keep the log filters, the selected time range,
  drag-to-select, flagged-block markers and bucket details. They stay while
  the page's filters change, as long as the log page is open.
- **Mock mode:** with `VITE_MOCK_HISTOGRAM`, the controls still render. The
  sample data ignores the bucket size, as it ignores filters.

## Requirements
- No backend, API contract or AGENTS.md change.
- Keep `TimelineChart`'s drawing, selection and accessibility unchanged in
  Lines mode. Draw the bars in a separate small component, so #180's changes
  to the line series stay easy to merge.
- **Tests:**
  - Vitest with mocked histogram responses, every test name starting with
    `US-9-T-2`;
  - run `npm run lint`, `npm run build` and `npm test` in `frontend/`.

## Acceptance criteria
1. The header shows labelled Bucket size and Chart controls, defaulting to
   Auto and Lines.
2. With Auto, the histogram request has no `interval`. Choosing a bucket size
   requests that `interval`, and the header shows the returned interval.
3. Changing the bucket size keeps the log filters and the selected range in
   the request, and a late response from the previous setting is ignored.
4. Bars draws one bar per series for every bucket, with heights proportional
   to the counts on the same scale as Lines. Lines draws today's polylines.
5. Switching between Lines and Bars makes no new request and keeps the
   selected range, the flagged markers and the bucket details.
6. Both settings stay when the page's filters change.
