---
id: US-6-T-4
story: US-6
sprint: 4
assignee: Stepan Muradkhanyan
estimate_hours: 4
---

# Show the latest accuracy report on an Accuracy page in the app

## Description
Serves US-6 (see how accurate the system is; GitHub #6, task #105). Someone evaluating the tool can open an **Accuracy** page and see how often the question box answers correctly and how well the anomaly detector scores, without reading the repository. This slice adds `GET /api/accuracy`, which serves the latest accuracy report, and the page that shows it.

Out of scope: producing the report (`python -m eval.report`, US-6-T-3, #104), running the evaluation (US-6-T-5), and any history or charts of past runs.

## Specs
- **Report file.** The backend reads a JSON file at the path in the `ACCURACY_REPORT_PATH` environment variable. The default is `eval/results/latest_report.json` from the repository root. Its shape:
  ```json
  { "generated_at": "2026-11-22T18:00:00Z",
    "questions": { "model": "claude-haiku-5-5", "set": "questions_v1", "total": 30, "correct": 24,
                   "by_answer_type": { "count": { "total": 12, "correct": 11 } } },
    "detector": { "model": "deeplog-hdfs-v1",
                  "splits": { "hdfs_v1": { "precision": 0.883, "recall": 0.912, "f1": 0.897 },
                              "hdfs_v2": { "precision": 0.727, "recall": 0.998, "f1": 0.841 } } } }
  ```
- **`GET /api/accuracy`:**
  - `200` with the report file's JSON, unchanged.
  - `404 {"detail": "No accuracy report yet."}` when the file doesn't exist.
  - `500 {"detail": "The accuracy report can't be read."}` when the file isn't valid JSON, or lacks `questions` or `detector`.
  - The endpoint lives in a new router, `backend/app/api/accuracy.py`, included in `app/main.py`. It reads the file through a FastAPI dependency, `get_accuracy_report`, so tests can point it at a temporary file.
- **Top bar:** gains an **Accuracy** link next to the wordmark that opens `/accuracy`. `frontend/src/router.ts` gains `accuracyPath()` and `matchAccuracyPath(path)`.
- **Accuracy page** (new `frontend/src/pages/AccuracyPage.tsx`), loaded with a new `getAccuracy()` in `frontend/src/api.ts`. It shows:
  - **Question answering:** overall accuracy as a percentage with one decimal, plus the count, for example "80.0% (24 of 30)"; the model, the question set, and a table by answer type.
  - **Anomaly detector:** precision, recall and F1 for each split, with three decimals, and the model.
  - **The report's date,** as `generated_at` in UTC, for example "2026-11-22 18:00 UTC".
  - **A one-line explanation** under each section, for example "Share of evaluation questions answered correctly" and "F1 balances missed anomalies against false alarms".
- **States:**
  - while loading: "Loading accuracy…";
  - on `404`: "No accuracy report yet." plus "Run `python -m eval.report` to create one.";
  - on any other error: the error message and a **Try again** button.

## Requirements
- **Report format:** the JSON above is the contract between this task and US-6-T-3 (#104). Agree it with #104's owner before implementing. If it changes, update this task file in a later commit and add the agreed format to AGENTS.md.
- **No existing behavior changes:** the existing pages, routes and endpoints keep working, and all existing backend tests keep passing.
- **Read-only:** no new backend dependencies. The endpoint never writes or regenerates the report.
- **Frontend tests:** they use the test runner from #125 (Setup 11), so this task's pull request merges after #125.
- **Docker Compose:** the backend container only sees `backend/`. Docker Compose mounts `eval/results` read-only into the backend and sets `ACCURACY_REPORT_PATH` (agree the change with the compose owner).
- **Looks:** light and dark mode, and phone width without sideways page scrolling, as on the existing pages.

## Acceptance criteria
1. When the report file exists, `GET /api/accuracy` returns `200` with its JSON unchanged.
2. When the report file is missing, `GET /api/accuracy` returns `404` with `{"detail": "No accuracy report yet."}`.
3. When the report file isn't valid JSON or lacks `questions` or `detector`, `GET /api/accuracy` returns `500` with `{"detail": "The accuracy report can't be read."}`.
4. The top bar has an **Accuracy** link, and opening `/accuracy` shows the Accuracy page.
5. Given the example report, the page shows "80.0% (24 of 30)" for question accuracy and the per-answer-type counts.
6. Given the example report, the page shows precision, recall and F1 for `hdfs_v1` and `hdfs_v2` with three decimals, for example "0.897".
7. The page shows both model names and the report date "2026-11-22 18:00 UTC".
8. When `GET /api/accuracy` returns `404`, the page shows "No accuracy report yet." and the `python -m eval.report` hint.
