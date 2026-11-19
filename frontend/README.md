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

## Checks

```bash
npm run lint
npm run build
```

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
