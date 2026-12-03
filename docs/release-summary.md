# Release Summary: LogWhisperer v1.0

**Product:** LogWhisperer · **Team:** LogWhisperer (Andre, Austin, Gantamir, Stanley, Stepan) · **Date:** November 30, 2026; updated December 2, 2026

November 30, 2026. Stories 1–8 checked on `main` at `d0e9cb7`. Stories 1–4 were accepted in earlier sprints, Stories 5–8 by the Product Owner on November 29, and Story 10 on November 30 after #182 and #192 merged (`main` at `e990041`). Story 9 is partial until Sprint 4 ends on Tuesday, December 1. On November 30 all stories were rechecked as user scenarios on the release candidate `f0a0580`, and all 11 passed ([test report](test-report.md#system-test-scenarios-on-the-release-candidate)). After #186 merged, the new candidate `main` at `86f8e2a` passed scenario 12 (chart settings) and every unit test.

**Update December 2, 2026:** #149 (keep chart choices) merged on December 1, and the Product Owner closed Story 9 as completed on December 2, so all ten stories (60 points) are done. v1.0 was published from `main` at `2cbd96e`: [GitHub release](https://github.com/stepm01/LogWhisperer/releases/tag/v1.0).

Related: [release plan](release-plan.md) · [release notes](release-notes.md) · [test report](test-report.md) · [user guide](user-guide.md) · [results](results.md)

## Key user stories and acceptance criteria

✅ met on `main` · ◐ partly met · ❌ not met

### Story 1: Upload a log file and browse it (5 pts, Must): accepted in Sprint 1

*As an on-call engineer, I want to upload a log file and see it parsed into a readable list, so that I can browse logs in one place.*

| Criterion | | Evidence |
|---|---|---|
| I can upload a .log or .txt file from the browser | ✅ | Upload page; `POST /api/logs/upload` |
| Each line shows timestamp, level, component and message in separate columns | ✅ | Log table |
| Lines that fail to parse are still shown, as raw text | ✅ | `parsed: false` lines keep `raw` |
| A 100,000-line HDFS sample loads and is browsable in under 60 seconds | ✅ | 100,001 lines in 8.7 s locally, 7.4 s in Docker ([test report](test-report.md)) |
| An unsupported or empty file shows a clear error message | ✅ | 400 "File is empty." / "Only .log and .txt files are supported." |

### Story 2: Filter logs by keyword, level and time (3 pts, Must): accepted in Sprint 1

*As an on-call engineer, I want to filter logs by keyword, level and time range, so that I can narrow down an incident.*

| Criterion | | Evidence |
|---|---|---|
| Keyword search returns matching lines | ✅ | `q` filter |
| I can filter by level | ✅ | INFO, WARN, ERROR for HDFS; BGL's six levels |
| I can filter by a start and end time | ✅ | `start` / `end` |
| Filters combine (keyword + level + time together) | ✅ | 360 lines for "PacketResponder" + INFO + 21:00–21:10 |
| The number of matching lines is shown | ✅ | Result count |
| No matches shows an empty-state message, not a blank page | ✅ | Empty state |

### Story 3: See unusual log sequences flagged (8 pts, Must): accepted in Sprint 3

*As an on-call engineer, I want to see which log sequences the system thinks are unusual, so that I know where to look first.*

| Criterion | | Evidence |
|---|---|---|
| A baseline anomaly detector is trained on labeled HDFS data | ✅ | `lookup-rule-hdfs-v1` |
| Flagged sequences are highlighted in the log view | ✅ | "⚠ Unusual" rows and the Unusual blocks panel |
| Each flag shows a score | ✅ | Score column |
| Precision, recall and F1 on a held-out test set are recorded in the repo | ✅ | hdfs_v1 F1 0.990, hdfs_v2 F1 0.978 ([results](results.md)) |

### Story 4: Ask a question in plain English (8 pts, Must): accepted in Sprint 3

*As an on-call engineer, I want to ask a question about my logs in plain English and get an answer with the supporting log lines, so that I don't have to write search queries by hand.*

| Criterion | | Evidence |
|---|---|---|
| Answers counting and listing questions on the HDFS sample | ✅ | 30/30 on questions_v1, 64/65 on questions_v2 |
| Shows the log lines the answer came from | ✅ | Up to 20 cited evidence lines |
| Shows the search query that was generated | ✅ | "Show query" |
| Says "I don't know" instead of guessing when nothing matches | ✅ | `no_match` → "I don't know." |
| At least 28 of the first 30 evaluation questions | ✅ | 30/30 |

### Story 5: See errors and anomalies over time (5 pts, Must): accepted November 29

*As an on-call engineer, I want to see a chart of errors and anomalies over time, so that I can see when the problem started.*

| Criterion | | Evidence |
|---|---|---|
| Line chart of error count per time bucket | ✅ | Timeline with Total, WARN and ERROR series (BGL: its own levels) |
| Flagged anomalies are marked on the chart | ✅ | Flagged-block markers per bucket (146 on the HDFS demo) |
| Selecting a range on the chart filters the log list to that range | ✅ | Drag or keyboard selection sets From/To |
| Works on the full HDFS sample without freezing the page | ✅ | Speed check test (#101); 155 buckets on the demo file |

### Story 6: See how accurate the system is (5 pts, Should): accepted November 29

*As a team lead evaluating the tool, I want to see how accurate the answers and anomaly flags are, so that I know whether to trust them.*

| Criterion | | Evidence |
|---|---|---|
| An evaluation set of at least 65 questions with verified answers is in the repo | ✅ | `eval/questions_v2.jsonl` (65) |
| One command runs the evaluation and prints accuracy | ✅ | `python -m eval.run`, then `python -m eval.report` |
| Detector F1 is reported next to question-answering accuracy | ✅ | Report and Accuracy page |
| Results are updated at the end of every sprint | ✅ | Sprint 3 and Sprint 4 runs in [results](results.md); the latest report is from the November 29 run (64/65) |

### Story 7: Get a root-cause summary for an anomaly (5 pts, Should): accepted November 29

*As an on-call engineer, I want a short summary of what probably caused a flagged anomaly, so that I can start fixing it faster.*

| Criterion | | Evidence |
|---|---|---|
| Summary is 5 sentences or fewer | ✅ | Enforced by `summarize_block` |
| Every claim cites specific log lines | ✅ | Checked citations; clickable "Line N" in "Explain this block" |
| Says so when there isn't enough evidence | ✅ | `insufficient_evidence` → "Not enough evidence to explain this block" |
| Checked by hand on 10 anomalies; results noted in the issue | ✅ | #111: 6 of 7 summaries correct, 1 partly correct; 3 "insufficient evidence" |

### Story 8: Detect anomalies in a second log format (8 pts, Should): accepted November 29

*As an on-call engineer, I want anomaly detection to work on BGL supercomputer logs, not just HDFS, so that I can use it on more than one kind of system.*

| Criterion | | Evidence |
|---|---|---|
| BGL logs can be uploaded and parsed | ✅ | `bgl_demo.log`: format `bgl`, 99,988 of 100,000 lines parsed |
| Detector is evaluated on a BGL test split and F1 is recorded | ✅ | `bgl_v1` test: v1 F1 0.107, **v2 F1 0.678** ([results](results.md)) |
| The UI works without changes for BGL logs | ✅ | Same screens: BGL levels, "Unusual nodes", 3,091 flagged nodes, timeline, Ask |

### Story 9: Customize dashboard charts (5 pts, Could): closed December 2

*As an on-call engineer, I want to choose what the dashboard charts show, so that I can look at the data the way my incident needs.*

| Criterion | | Status |
|---|---|---|
| I can pick the field to group by | ◐ | Backend `group_by` merged and tested (#195, scenario 11); the chart picker isn't built |
| I can pick line or bar chart | ✅ | **Chart: Lines / Bars** (#186, merged); scenario 12 on `86f8e2a` |
| I can pick the time bucket size | ✅ | **Bucket size: Auto, 1 minute … 1 day** (#186, merged); scenario 12 on `86f8e2a` |
| My choices persist while I use the app | ✅ | #149 (PR #201, merged December 1): chart type and bucket size are kept in the URL and across reloads and files; **Reset chart** restores the defaults |

### Story 10: Use our fine-tuned model and compare it (8 pts, Could): accepted November 30

*As a team lead evaluating the tool, I want to switch question answering to our own fine-tuned model and compare it with the API model, so that we know whether a small model can replace the paid API.*

| Criterion | | Evidence |
|---|---|---|
| A small open model is fine-tuned on question-to-query pairs | ✅ | Qwen2.5-Coder-1.5B + LoRA on the training pairs from #150 (#182, $0 on a free GPU; 32/32 on validation) |
| The UI has a toggle between the API model and our model | ✅ | **Query model** selector (#187); `/api/ask` answers with our model when it's chosen (#192). Our model runs locally with `training/serve_query_model.py` |
| A comparison table on the evaluation set shows accuracy, speed and cost for both | ✅ | 65 questions ([results](results.md#our-model-vs-the-api-model), #193): API 64/65, 4.9 s, $0.089 per 100; ours 33/65, 8.8 s, $0.028 per 100 |

## Known bugs and problems

| # | Problem | Impact | Workaround or plan |
|---|---|---|---|
| 1 | **BGL end-of-minute time filter.** An end time like `15:42` is sent as `15:42:59`, but BGL timestamps keep microseconds, so a line at `15:42:59.675872` is left out (found in #176). | The last second of a selected BGL range can be missing | Pick an end time one minute later. Fix: send `:59.999999` (backlog) |
| 2 | **BGL detector recall is 0.574** on the test split. New failure types that never appeared in training (for example events B32 and B34) are not flagged. | Some real BGL failures aren't flagged | Results are documented; retraining on more recent data is backlog |
| 3 | **The HDFS model judges whole blocks.** Uploads cut through blocks, such as the first 100k lines of the raw log, get more false flags (about 8% flagged, a quarter of them real). | False flags on partial files | Use whole-block files such as `hdfs_demo.log` |
| 4 | **Accuracy page shows only the HDFS detector splits.** The BGL scores are in `docs/results.md` but not in the report. | BGL accuracy isn't visible in the app | Backlog: add `bgl_v1` to `eval.report` |
| 5 | **Timeline wording on BGL files:** the legend now says "Flagged nodes" (#186), but the note under the chart still says "Flagged blocks are counted…". | Wording only | Read "blocks" as nodes on BGL files. Fix the note (backlog) |
| 6 | **"Only lines in flagged blocks"** works for at most 200 blocks; `bgl_demo.log` has 3,091 flagged nodes, so the toggle is unavailable there. | Can't show all flagged BGL lines at once | Choose one node in Unusual nodes |
| 7 | **1 of 65 evaluation questions is answered wrong** in the latest run (a count question: counts 25/26). | Some answers are wrong | Cited lines and the query are always shown, so answers can be checked |
| 8 | **One of 7 hand-checked summaries** attributed a deleted replica to a node its cited lines don't name. | A summary claim can overreach | Citations are shown; check the cited lines |
| 9 | **Docker: stale frontend dependencies.** After `frontend/package.json` changes, the `frontend-node-modules` volume keeps old packages and Vite fails with "Cannot find package 'vitest'". | Frontend container exits after an update | `docker compose run --rm --no-deps frontend npm ci`, then `docker compose up -d frontend` (in the README) |
| 10 | **Old uploads** made before event IDs or block timestamps existed don't have them. | Missing markers for old files | Re-upload the file |
| 11 | **Our fine-tuned model answers 33 of 65 questions correctly**, and none of the 12 "when" questions, because its training pairs had none. It also needs its own server running (`training/serve_query_model.py`). | Wrong or "I don't know" answers when it's chosen | The API model stays the default; the selector switches back. Retraining with time and yes/no pairs is backlog |

## Product backlog after v1.0

| Item | Source | Priority |
|---|---|---|
| Add a group-by picker on the chart (the backend is merged in #195) | Story 9 | Could |
| Say "nodes" instead of "blocks" in the note under the BGL chart | Known problem 5 | Could |
| Retrain our model with time and yes/no questions to close the gap with the API model (33/65 vs 64/65) | Known problem 11 | Could |
| Fix the BGL end-of-minute time filter | Known problem 1 | Should |
| Raise BGL recall: train on more recent data or add a sequence model | Known problem 2 | Should |
| Show BGL detector scores on the Accuracy page | Known problem 4 | Could |
| Use the LSTM in backend scoring (#112, closed as not planned: lower F1 than the lookup rule) | Story 3 | Won't (for now) |
| Live log streaming, user accounts, alerting | Original scope | Out of scope |

## Release documents

| Document | Where |
|---|---|
| Installation, setup and dependencies | [README](../README.md) (Docker Compose, model files, API key); dependencies in `backend/requirements.txt`, `frontend/package.json`, `training/requirements.txt` |
| User guide | [user-guide.md](user-guide.md) |
| Demo script | [demo.md](demo.md) |
| Design and contracts | [AGENTS.md](../AGENTS.md) (schemas, indexes, HTTP API), [decisions.md](decisions.md) (why each tool and approach) |
| Scrum documents | [release plan](release-plan.md), sprint plans and reports ([1](sprints/sprint-1.md), [2](sprints/sprint-2.md), [3](sprints/sprint-3.md), [4](sprints/sprint-4.md)), [working agreements](working-agreements.md) (Definition of Done, code style), kickoff guides `docs/sprint-*-kickoff.md` |
| Test plan and report | [test-plan.md](test-plan.md), [test-report.md](test-report.md) |
| Model and evaluation results | [results.md](results.md), `training/README.md`, `eval/README.md` |
