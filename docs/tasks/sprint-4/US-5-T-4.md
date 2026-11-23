---
id: US-5-T-4
story: US-5
sprint: 4
assignee: Austin Lien
estimate_hours: 3
---

# Filter log lines by selecting a range on the timeline

## Description
Serves US-5 (see errors and anomalies over time; GitHub #5, task #100).
An engineer can already see activity on #99's timeline; this slice lets them
select the interesting time buckets and inspect just those log lines. This
Sprint 3 carry-over is specified for Sprint 4 on November 20, 2026, before
implementation. Out of scope: anomaly-count aggregation (#143), changes to
backend contracts, BGL, model selection, and other timeline features.

## Specs
- Add range-selection helpers in `frontend/src/timelineRange.ts`, pointer and
  keyboard selection in `TimelineChart` (with a small helper hook if needed),
  and pass range state/callbacks through `LogTimeline` from `LogsPage`.
  Use the existing `FilterBar`, `readParams`, `toSearchParams` and `toLogsQuery`.
- A selection covers whole selected buckets, in either drag direction. Set
  `start` to the earliest bucket's start minute in UTC, and `end` to the last
  minute of the latest bucket (bucket start + interval - one minute). Existing
  `toLogsQuery` adds `:00` and `:59` for inclusive API bounds. For example,
  choosing the 20:30 and 20:45 buckets of a 15m histogram applies
  `start=2008-11-09T20:30` and `end=2008-11-09T20:59`; the following bucket at
  21:00 is excluded. Support all six existing intervals and date rollovers.
- Mouse, pen and touch use Pointer Events and pointer capture. Start a drag
  in the plot, snap each endpoint to the nearest displayed bucket, clamp
  releases outside the plot, and preview the included buckets without sending
  requests. Release commits once, including a single-bucket click/drag.
  Only a primary pointer with its primary button may begin a selection.
  Pointer cancellation, lost capture, Escape, or replacing/unmounting the
  chart discards an unfinished selection. Touch keeps vertical page scrolling.
- The SVG is keyboard focusable when selection is enabled. Left/Right move
  between buckets; Home/End move to the first/last bucket. Enter/Space anchors
  a range and Enter/Space again applies it. Escape cancels. Show the cursor,
  preview and instructions. Existing focusable bucket details keep working.
- Committing updates the existing URL minute parameters, the FilterBar's From
  and To fields, the table and matching count, and the histogram through the
  existing request lifecycle. Reset page to 1 and clear cited-line focus;
  preserve search, levels, selected block or flagged-only mode, and page size.
  Never apply a change before pointer release or keyboard confirmation.
- Highlight buckets overlapping the currently applied URL time range, including
  a range entered manually in FilterBar. Keep the exact manually entered minute
  bounds; highlighting does not expand or rewrite them. One-sided ranges are
  supported. Render a visible UTC range description as well as the highlight.
- `Clear range` removes only start/end and resets page to 1, preserving all
  other filters and controls. It remains available while the timeline is
  loading, empty or failed, so a user can recover from a range with no results.
  Existing Clear filters and cited-line navigation also clear the highlight.
- Continue to handle real histograms with no `flagged` field. Selection needs
  only the existing interval and bucket starts; #143 is not an implementation
  dependency. Tests and browser checks use fake responses or the labeled
  histogram mock. No backend contract change or runtime dependency is needed.
- Use existing theme variables. The preview and applied selection have borders
  and a text description; keyboard focus and the selection work at phone width
  in both themes without adding horizontal overflow.
- Start this branch from current main, commit this file alone, and push
  `US-5-T-4-base` before code. Then merge the unmerged #99 prerequisite without
  rewriting either base tag. Open a draft PR against `task/US-5-T-3`, so its
  review diff contains only #100 and this task file. After #99 merges, retarget
  to main and verify that `git log --oneline --reverse origin/main..` starts
  with this task's spec, and the task-file diff contains only this file, before
  review/merge. Do not merge #100 into its prerequisite branch.

## Requirements
- No new dependencies. Use React/TypeScript, SVG, Vitest/React Testing Library
  and the existing request/URL contracts. Keep #99's chart, anomaly markers,
  UTC details, loading/error states and cancellation behavior intact.
- Tests need no OpenSearch, model, dataset or API key. Every new test name
  starts with `US-5-T-4` and lives in `*.test.ts` or `*.test.tsx`.
- Run `npm test`, `npm run lint` and `npm run build` in frontend, plus the
  eval/scripts checks required by the kickoff until #114 merges. Check actual
  mouse/touch/keyboard behavior and responsive layout in a browser.
- Preserve immutable spec commits/tags. Keep the card In progress while draft;
  obtain teammate approval and passing CI before a merge commit to main.

## Acceptance criteria
1. For each supported interval, the helper converts forward/reverse and
   single-bucket selections into the correct UTC whole-minute bounds, including
   midnight/day rollovers, without including the next bucket.
2. Pointer dragging previews a bounded selection without changing the URL or
   requesting logs; release applies once, supports reverse/single-bucket
   selection and clamps to the plot even if released outside it.
3. Secondary buttons/pointers cannot start or overwrite a selection. Escape,
   pointer cancellation/lost capture and a query change discard unfinished
   selections without applying filters.
4. A keyboard user can select the same buckets with Left/Right, Home/End and
   Enter/Space, see the preview/cursor and cancel with Escape; ordinary bucket
   detail focus remains usable.
5. Applying a range updates the URL, FilterBar's From/To, table count and log
   query with inclusive bounds, resets page to 1, and preserves all non-time
   filters, block/flagged mode and page size.
6. Manual From/To edits and external URL changes update the visible range and
   highlighted overlapping buckets, without rewriting exact minute bounds;
   one-sided ranges also highlight correctly.
7. Clear range removes only time filters and refreshes the table/histogram,
   including from an empty/error/loading timeline, while other filters remain.
   Existing Clear filters and cited-line navigation remove the highlight too.
8. Selection works with histograms lacking `flagged`, across empty activity
   buckets and a one-bucket histogram; an empty histogram has no selectable
   plot. Existing #99 tests still pass.
9. A browser check confirms mouse and touch selection, keyboard confirmation,
   correct UTC bounds in a non-UTC browser, and a visible theme-aware preview
   at phone/desktop widths without page overflow.
