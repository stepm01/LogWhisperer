# Test Plan and Report: LogWhisperer v1.0 (part 1, test plan)

**Product:** LogWhisperer · **Team:** LogWhisperer (Andre, Austin, Gantamir, Stanley, Stepan) · **Date:** November 30, 2026

How we test LogWhisperer, what each level covers and when the release passes. Part 2, the [test report](test-report.md), holds the system test scenarios with Pass/Fail for the release candidate and the unit test results.

## Scope

**In scope:**

- log parsing (HDFS and BGL);
- upload, indexing, browsing and filtering;
- anomaly scoring and its endpoints;
- the histogram and timeline;
- question answering with guarded queries and cited evidence;
- root-cause summaries;
- the accuracy report and page;
- the training and evaluation code;
- setup from a fresh clone.

**Out of scope:** load testing beyond the 100,000-line sample, security testing beyond the query guardrails, browsers other than current Chrome and Safari, and any production deployment.

## Test levels

| Level | Tool | What it covers | Where | When |
|---|---|---|---|---|
| Backend unit and API | pytest, FastAPI `TestClient`, ruff | Parsers, event matchers, format detection, query builders, guardrails, scoring, every endpoint's success and error contract | `backend/tests/` | Every PR (CI) |
| Training and evaluation code | pytest, ruff | Data splits, model export, lookup rules v1/v2, LSTM utilities, fine-tune scoring, evaluation verifier, runner and report, sample scripts | `training/tests/`, `eval/tests/`, `scripts/tests/` | Every PR (CI) |
| Frontend components | Vitest, React Testing Library, jsdom, ESLint, `tsc` | Upload, log table, filters, anomaly panel, Explain, Ask panel, timeline (rendering, selection, keyboard), Accuracy page; loading, error and empty states | `frontend/src/**/*.test.tsx` | Every PR (CI) |
| Model evaluation | `training/` scripts, Weights & Biases | Precision, recall and F1 on held-out, fixed splits (`hdfs_v1`, `hdfs_v2`, `bgl_v1`); thresholds and caps chosen on validation only | [results.md](results.md) | When a model changes |
| Question-answering evaluation | `python -m eval.run`, `python -m eval.report` | Accuracy on 65 questions whose answers are verified independently of the model (`python -m eval.verify`) | `eval/` | Each sprint |
| Hand checks | Manual review | Root-cause summaries on 10 flagged blocks: citations real, claims supported, at most 5 sentences | #111, [results.md](results.md) | Once per summary change |
| End to end | Browser plus API calls on a running stack | The demo flow on real data: upload, filter, flagged blocks, timeline, Ask, Explain, Accuracy, BGL | [demo.md](demo.md) | Before the release |
| Fresh-clone setup | README only | Clone, configure `.env` and model files, `docker compose up`, first upload | [release-checklist.md](release-checklist.md) | Before the release |
| Performance | Timed upload; timeline speed test | 100,000-line upload in under 60 s (Story 1); the timeline stays responsive on the full sample (Story 5) | Test report; #101 | Before the release |

## Rules for automated tests

- **No external services in CI:** tests never need a running OpenSearch, an API key or a real model file. Endpoints take their search client, language model client, indexers and scorer through FastAPI dependencies, so tests use fakes and small temporary model files (AGENTS.md).
- **One test per acceptance criterion:** every graded task names its tests `test_US_X_T_Y_…` (Python) or `'US-X-T-Y …'` (TypeScript).
- **Contracts are tested exactly:** status codes, field names and error messages match `AGENTS.md`.
- **Bugs get a regression test** before the fix is merged.
- A PR merges only when all four CI jobs pass and a teammate has approved it ([working agreements](working-agreements.md)).

## Test data

| Data | Use |
|---|---|
| `data/samples/hdfs_demo.log` | 100,001 lines, 5,131 whole blocks (SHA-256 starts `f214240d`): end-to-end tests, evaluation questions, the demo |
| `data/samples/hdfs_100k.log` | First 100,000 lines of HDFS: the upload speed check |
| `data/samples/bgl_demo.log` | 100,000 BGL lines with labels removed: BGL end to end and the demo |
| Loghub `HDFS_v1`, `BGL` | Model training and evaluation on fixed splits |
| `backend/tests/fixtures/` and inline fixtures | Small hand-made inputs for unit tests |
| `eval/questions_v1.jsonl`, `eval/questions_v2.jsonl` | 30 and 65 questions with verified answers |

Datasets and model files are never committed; scripts recreate them (`scripts/README.md`, `training/README.md`).

## Traceability: stories to tests

| Story | Automated tests | Other checks |
|---|---|---|
| 1 Upload and browse | `test_parsing.py`, `test_upload.py`, `test_indexing.py`, `LogTable.test.tsx` | Upload timing |
| 2 Filter | `test_logs.py`, `test_queries.py`, `LogsPage.test.tsx` | End-to-end combined filter |
| 3 Flagged sequences | `test_events.py`, `test_anomaly_model.py`, `test_anomaly_scoring.py`, `test_anomaly_storage.py`, `test_anomalies.py`, `LogsPage.test.tsx` | Model F1 on hdfs_v1/v2 |
| 4 Ask | `test_query_agent.py`, `test_query_guard.py`, `test_answer_agent.py`, `test_retrieval.py`, `test_ask.py`, `test_ask_integration.py`, `eval/tests/` | 30/30 and 64/65 evaluation |
| 5 Timeline | `test_histogram.py`, `test_histogram_flagged.py`, `test_anomaly_timestamps.py`, `test_timeline.py`, `TimelineChart.test.tsx`, `LogTimeline.test.tsx`, `TimelineSelection.test.tsx`, `timelineRange.test.ts`, `LogsPage.range.test.tsx` | Drag to filter on the demo file |
| 6 Accuracy | `eval/tests/test_report.py`, `test_run.py`, `test_scoring.py`, `test_accuracy_api.py`, `AccuracyPage.test.tsx` | Report on the 65 questions |
| 7 Summaries | `test_summary.py`, `test_summary_api.py`, `test_summary_storage.py`, Explain tests in `LogsPage.test.tsx` | Hand check of 10 blocks (#111) |
| 9 Custom charts | `test_histogram_group_by.py`, `TimelineSettings.test.tsx`, `TimelineChart.test.tsx` | Scenarios 11 and 12 |
| 10 Our model | `test_our_model.py`, `test_ask.py`, `training/tests/`, `AskPanel.test.tsx` | 65-question comparison (#193), scenario 10 |
| 8 BGL | `test_bgl_parsing.py`, `test_bgl_events.py`, `test_anomaly_bgl.py`, `training/tests/test_bgl.py`, `test_bgl_v2.py`, `scripts/tests/test_make_bgl_sample.py`, `LogsPage.bgl.test.tsx`, `BglScreens.test.tsx`, `levels.test.ts` | `bgl_v1` F1, BGL demo upload |

## Entry and exit criteria

**Start release testing when:** all PRs planned for the release are merged into `main`, and CI is green on the candidate commit.

**The release passes when:**

1. all four CI jobs pass on the release commit;
2. every end-to-end check in the test report passes, or its failure is listed as a known problem in the [release summary](release-summary.md);
3. the fresh-clone check succeeds;
4. no open defect blocks a Must story.

## Roles

| Who | Responsibility |
|---|---|
| Each task owner | Writes the tests for their acceptance criteria |
| PR reviewer | Checks that the tests cover the criteria and pass |
| Release owner (Austin) | Runs the demo rehearsal |
| A teammate other than the release owner | Fresh-clone check |
| Product Owner (Stepan) | Accepts stories against their criteria at the sprint review |
