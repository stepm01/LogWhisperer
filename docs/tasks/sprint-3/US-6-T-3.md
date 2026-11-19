---
id: US-6-T-3
story: US-6
sprint: 3
assignee: Stanley Shen
estimate_hours: 3
---

# Report question accuracy next to detector F1 with one command

## Description
Serves US-6 (see how accurate the system is; GitHub #6, task #104). Today the question box's accuracy lives in a details file from `python -m eval.run`, and the anomaly detector's scores live in the run tables of `docs/results.md`, so nobody sees them together. This slice adds `python -m eval.report`. It reads the latest question run and the detector's test scores on `hdfs_v1` and `hdfs_v2`, then:
- prints them in one table;
- fills in the "Current models used by the app" table in `docs/results.md`;
- writes `eval/results/latest_report.json`, which the Accuracy page (US-6-T-4, #105) serves.

It makes no API calls, so it's free to run.

**Timing, stated openly:** this task file was written on 2026-11-18, after Sprint 3 ended (Nov 15), and is submitted late for Sprint 3. Our team adopted the course task workflow this week (#124), and my earlier Sprint 3 pull requests (#96, #119) have no task files.

Out of scope:
- running the evaluation or training (`eval.run`, `training/train.py`);
- the `GET /api/accuracy` endpoint and the Accuracy page (US-6-T-4);
- any history or charts of past runs.

## Specs
- **Command:** `python -m eval.report [--run PATH] [--detector lookup-rule|deeplog]`, from the repository root.
- **Question run:**
  - `--run` names a details file written by `eval.run`.
  - Without `--run`, the report uses the most recently modified `data/processed/eval/eval-*.json`.
  - It reads `summary.correct`, `summary.total` and `summary.by_type` (values like `"11/12"`), and the `model` of each outcome.
  - The model is the outcomes' distinct non-empty models joined with `+`, or `unknown-model` if there are none.
  - The question set is read from the file name `eval-<set>-<model>-<YYYY-MM-DD>.json`, for example `questions_v1`. It falls back to the file's stem when the name doesn't have that form.
- **Detector scores:**
  - Read from the "Anomaly detection runs" table in `docs/results.md`, by exact run name. If a run name appears more than once, the last row wins.
  - `lookup-rule`, the default (the detector the app's scoring uses, #62), uses the runs `spike17-unseen-vector` (hdfs_v1) and `spike17-unseen-vector-v2` (hdfs_v2).
  - `deeplog` uses `deeplog-hdfs-v1` and `deeplog-hdfs-v2`.
- **Report file** `eval/results/latest_report.json`, in the format agreed in US-6-T-4's task file:
  ```json
  { "generated_at": "2026-11-18T21:00:00Z",
    "questions": { "model": "claude-haiku-5-5", "set": "questions_v1", "total": 30, "correct": 24,
                   "by_answer_type": { "count": { "total": 12, "correct": 11 } } },
    "detector": { "model": "lookup-rule",
                  "splits": { "hdfs_v1": { "precision": 0.995, "recall": 0.985, "f1": 0.990 },
                              "hdfs_v2": { "precision": 0.956, "recall": 1.000, "f1": 0.978 } } } }
  ```
  - `generated_at` is the current UTC time, to the second.
  - The JSON is written with 2-space indentation and a trailing newline.
- **Printed table**, one row per system:
  ```
  System               Model             Data           Score
  Question answering   claude-haiku-5-5  questions_v1   24/30 (80.0%)
  Anomaly detection    lookup-rule       hdfs_v1        F1 0.990 (P 0.995, R 0.985)
  Anomaly detection    lookup-rule       hdfs_v2        F1 0.978 (P 0.956, R 1.000)
  ```
- **`docs/results.md`:** in the "Current models used by the app" table, the report fills in the "Anomaly detection" and "Question answering" rows.
  - Anomaly detection: Run is the two run names, Split is `hdfs_v1, hdfs_v2`, and Test score is `F1 0.990 / 0.978`.
  - Question answering: Run is the details file's stem, Split is the question set, and Test score is like `24/30 (80.0%)`.
  - The "Chosen because" column and every other line of the file stay as they are.
- **Errors:** the command exits with code 1 and writes nothing in two cases.
  - No question run: "No question run yet: run python -m eval.run first."
  - A detector run missing from `docs/results.md`: "docs/results.md has no row for <run name>."
- **Files:**
  - new `eval/report.py`: `load_question_run`, `load_detector`, `build_report`, `format_table`, `update_current_models` and `main`;
  - new `eval/tests/test_report.py`;
  - `eval/README.md`;
  - the report format added to AGENTS.md;
  - `docs/results.md` and `eval/results/latest_report.json` filled in from the first real run.

## Requirements
- The report format is the contract with US-6-T-4 (#105). Use it exactly and add it to AGENTS.md's contracts.
- Only the standard library: no new dependencies, and no imports from `backend/`.
- No network or language-model calls.
- Read the details files as `eval.run` (#91) writes them; don't change `eval.run`.
- Don't change the run tables in `docs/results.md`; only the current-models table is rewritten.
- Tests use temporary files for the run, `docs/results.md` and the report, so they never touch the real ones.
- Never commit `data/processed/eval/` files.

## Acceptance criteria
1. Given a details file, the report's `questions` section has its model, set, total, correct and per-answer-type counts as integers.
2. Without `--run`, the most recently modified `eval-*.json` in the details folder is used.
3. The `detector` section has precision, recall and F1 for `hdfs_v1` and `hdfs_v2` from the named runs in `docs/results.md`, using the last row when a run appears twice. `--detector deeplog` switches to the DeepLog runs.
4. The report file matches the agreed format exactly: the keys above, `generated_at` in UTC ending in `Z`, 2-space indentation and a trailing newline.
5. The printed table has one question-answering row and one row per split, formatted as above.
6. Only the "Anomaly detection" and "Question answering" rows of the current-models table change, with "Chosen because" kept. Running the report a second time leaves `docs/results.md` as the first run left it.
7. With no details file, the command exits with code 1 and "No question run yet: run python -m eval.run first.", and writes neither file.
8. When a detector run is missing from `docs/results.md`, the command exits with code 1 and "docs/results.md has no row for <run name>.", and writes neither file.
9. The command makes no network connections.
