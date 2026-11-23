# LogWhisperer frontend

React + TypeScript (strict), built with Vite. Read [`AGENTS.md`](../AGENTS.md) for the API contract and team rules.

## Run it

Needs Node 20.19 or newer.

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

The app talks to the backend at `VITE_API_URL` (default `http://localhost:8000`). To change it, copy `.env.example` to `.env` and edit it.

On the log page, choosing an unusual block filters the table to that block and stores the choice as `?block=...`.
"Only lines in flagged blocks" sends the loaded flagged IDs as repeated `block_id` values and stores the table mode as `?flagged=1`.

### Sample anomaly scores (until #63)

`GET /api/anomalies` isn't merged yet, so the "Unusual blocks" panel can use sample data instead: set `VITE_MOCK_ANOMALIES=true` in `.env` (`.env.example` already does), then upload the demo sample `data/samples/hdfs_demo.log` (made by `scripts/make_demo_sample.py`, #57). The sample flags its 150 labelled anomalous blocks with made-up scores, and the panel says "Sample anomaly data". Without the flag, the panel says scores aren't available yet. Delete `src/mocks/` and the flag once #63 is merged.

### Sample question answers (until #69)

Set `VITE_MOCK_ASK=true` in `.env` to use the question and answer panel without
the ask endpoint or an API key. The mock's normal answer cites line 1 of
`hdfs_demo.log`. Questions containing `cpu`, `unknown`, or `errors` demonstrate
the unsupported, no-match, and answered-zero states. Remove the flag and mock
after `POST /api/ask` is merged.

To see the "Connected" status, start the backend too:

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Timeline (#99)

The activity timeline uses `GET /api/logs/histogram` with the same file and
filters as the log table. Pagination does not affect it. Total is solid, WARN
is dashed and ERROR is dotted. Hover over or focus a bucket to inspect exact
counts and UTC times. Diamonds and numbers mark positive `flagged` counts.
The current backend omits `flagged`; until #143 merges, the chart shows real
line activity with **Anomaly markers unavailable**. Missing counts never mean
zero. A failed request has its own retry and never falls back to sample data.

To preview markers without a backend, set `VITE_MOCK_HISTOGRAM=true` and restart
Vite. The chart says **Sample timeline data**: these fixed synthetic counts
ignore both the uploaded file and filters and do not match the anomaly panel.
The default is `false`. The fixture in `src/mocks/mockHistogram.ts` exercises
#143's proposed `{ interval, buckets: [{ start, total, levels, flagged }] }`
shape, including a zero-line bucket with a flagged block. The proposal counts
flagged blocks file-wide by first timestamp within the time range, independent
of text/level/block filters, and omits blocks without timestamps. Final contract
confirmation and real demo marker alignment remain pending #143; the optional
frontend field is rollout compatibility, not a backend contract change.

Drag across the plot to select whole time buckets (#100). The dashed preview
applies on release; reversing direction works too. A 15-minute selection of
20:30 and 20:45 sets From to 20:30 and To to 20:59 UTC, excluding the next
bucket at 21:00. The URL, time fields, log count and table stay synchronized.
Other filters and page size remain; selection resets pagination to page 1.

For keyboard selection, focus the plot, move with Left/Right or Home/End,
press Enter/Space to anchor, move to the other endpoint, then press Enter/Space
again to apply. Escape cancels an unfinished selection. Touch supports
horizontal selection and preserves vertical page scrolling. Manual From/To
edits highlight overlapping buckets without changing the entered bounds.
**Clear range** removes only time filters and is available even if the chart
is empty, loading or failed. Exact UTC bounds appear above the chart.

## Checks

```bash
npm run lint
npm run build
npm test
```

`npm test` runs Vitest once and exits, using jsdom for browser APIs, React Testing
Library to render components, and jest-dom for readable DOM assertions. Tests
need no backend, OpenSearch, dataset or API key. The frontend CI job runs them
after lint and build; a test failure fails the job.

Put component tests in `src/**/*.test.tsx` and non-JSX tests in `src/**/*.test.ts`.
Import `describe`, `it`, `expect` and mocks from `vitest` explicitly; the shared
setup adds DOM matchers and cleans up rendered components after every test.
For a graded task, start each test name with its task ID, for example
`it('US-5-T-3 shows a marker for flagged buckets', ...)`. The `Setup-125` tests
in `src/components/LogTable.test.tsx` demonstrate the runner for infrastructure
work and are not a graded course task.

Use fake HTTP responses for components that load data. jsdom does not perform
real layout, so check responsive layout, color themes and browser interactions
in a browser as well. These tests complement those checks.

## Layout

- `src/api.ts`: typed client for the backend; response types match AGENTS.md
- `src/router.ts`: tiny router: `/` (upload) and `/logs/<file_id>` (log table)
- `src/logParams.ts`: the log page's URL state (page, rows per page, filters and block selection) and how it maps to `GET /api/logs`
- `src/pages/`: one component per page
- `src/components/`: `LogTable` (marks lines in flagged blocks), `AnomalyPanel` (flagged blocks by score; choosing one filters the table to its lines), `Pagination`, `FilterBar`, and `BackendStatus` (the top-bar indicator that checks `/api/health`)
- `src/components/AskPanel.tsx`: asks a question, shows its cited answer and reveals evidence in `LogTable`
- `src/anomalies.ts`: loads every flagged block of a file for the table
- `src/mocks/`: typed anomaly and question-answer fixtures used behind explicit environment flags
- `src/index.css`: all styles; colors are variables at the top
- `src/test/setup.ts`: shared Vitest DOM matchers and component cleanup
