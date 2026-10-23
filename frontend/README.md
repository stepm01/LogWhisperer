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
- `src/mocks.ts`: stand-ins for endpoints not merged yet (switches: `USE_MOCK_UPLOAD` and `USE_MOCK_LOGS` in `api.ts`)
- `src/router.ts`: tiny router: `/` (upload) and `/logs/<file_id>` (log table)
- `src/logParams.ts`: the log page's URL state (page, rows per page, filters) and how it maps to `GET /api/logs`
- `src/pages/`: one component per page
- `src/components/`: `LogTable`, `Pagination`, `FilterBar`, and `BackendStatus` (the top-bar indicator that checks `/api/health`)
- `src/index.css`: all styles; colors are variables at the top
