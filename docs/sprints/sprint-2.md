# Sprint 2: plan and report

| | |
|---|---|
| **Sprint goal** | Flag unusual log activity and answer questions in plain English |
| **Scrum Master** | Andre (@Andre-831) |
| **Product Owner** | Stepan (@stepm01) |
| **Stories** | Story 3: see unusual log sequences flagged (8 pts); Story 4: ask a question in plain English (8 pts) |
| **GitHub activity** | Planning issue closed October 27; Sprint 2 items closed November 1 – November 13, 2026 (formal dates were not recorded) |
| **Planning sources** | [Sprint 2 kickoff guide](../sprint-2-kickoff.md), planning issue [#73](https://github.com/stepm01/LogWhisperer/issues/73), milestone "Sprint 2" |

## Sprint plan

**Planned work (planning issue #73).**

- **Story 3:** match log messages to the HDFS event templates, chronological data split `hdfs_v2`, a DeepLog-style LSTM, score uploads in the backend, `GET /api/anomalies`, highlight flagged blocks, and tests.
- **Story 4:** evaluation set v1 (30 questions with verified answers), the query agent (question → guarded OpenSearch query), the answer step, `POST /api/ask`, the evaluation runner, the question box, and tests.
- **Setup and fixes:** a demo sample with WARN lines and anomalous blocks, team Weights & Biases and Hugging Face accounts, two upload bug fixes.
- **Contracts to confirm:** `event_id`, the `anomalies` index, `/api/anomalies` and `/api/ask`.

**Capacity.** The new tasks totaled 67 ideal hours. Capacity was about 85 hours: 5 people × about 10 h a week × 2 weeks, minus a 15% reserve. Each person aimed for about 17 hours. Suggested first cuts were #64 (polish) and #58.

The table lists the planned tasks plus #93, which was added during the sprint. Items #61 onward moved to Sprint 3.

| Issue | Item | Owner | Estimate | Status (checked Nov 29) |
|---|---|---|---|---|
| #55 | Task 1.10 – Fix: upload crashes on files that aren't valid UTF-8 | Austin | 1 h | Done 2026-11-05 |
| #56 | Task 1.11 – Fix: unparsed lines keep their trailing newline in `raw` | Andre | 1 h | Done 2026-11-05 |
| #57 | Setup 6 – Demo sample that includes WARN lines and anomalous blocks | Stepan | 2 h | Done 2026-11-02 |
| #58 | Setup 7 – Team Weights & Biases project and Hugging Face model repo | Stepan | 2 h | Done 2026-11-01 |
| #59 | Task 3.1 – Match log messages to event templates in the backend | Austin | 5 h | Done 2026-11-09 |
| #60 | Task 3.2 – Chronological data split (hdfs_v2) | Gantamir | 3 h | Done 2026-11-13 |
| #64 | Task 3.6 – Highlight flagged blocks in the log view | Stepan | 5 h | Done 2026-11-04 |
| #66 | Task 4.1 – Evaluation set v1: 30 questions with verified answers | Andre | 4 h | Done 2026-11-05 |
| #67 | Task 4.2 – Query agent: question to safe OpenSearch query | Stepan | 6 h | Done 2026-11-04 |
| #93 | Setup 8 – Run training/ lint and tests in CI | Gantamir | — | Done 2026-11-13 |
| #61 | Task 3.3 – Train a DeepLog-style LSTM on HDFS | Stanley | 8 h | Done 2026-11-19 |
| #62 | Task 3.4 – Score uploaded files for anomalies in the backend | Gantamir | 6 h | Done 2026-11-19 |
| #63 | Task 3.5 – Anomalies endpoint | Austin | 3 h | Done 2026-11-19 |
| #65 | Task 3.7 – Tests for anomaly scoring and endpoint | Stanley | 3 h | Done 2026-11-19 |
| #68 | Task 4.3 – Answer step: run the query and explain the result | Austin | 4 h | Done 2026-11-19 |
| #69 | Task 4.4 – Ask endpoint | Gantamir | 3 h | Done 2026-11-19 |
| #70 | Task 4.5 – Evaluation runner | Stanley | 3 h | Done 2026-11-19 |
| #71 | Task 4.6 – Question box and answer panel | Andre | 5 h | Done 2026-11-19 |
| #72 | Task 4.7 – Tests for the query agent and ask endpoint | Andre | 3 h | Done 2026-11-19 |

## Sprint report

**Outcome: sprint goal not met.** The groundwork for both stories was finished, but neither story reached users within the sprint. Both carried over and were accepted in Sprint 3.

**Delivered.**

- Event matching against the 29 canonical HDFS templates (E1–E29), stored as `event_id` on every line.
- The chronological split `hdfs_v2` and a whole-block demo sample with real anomalies.
- The query agent: a plain-English question becomes an OpenSearch query that passes server-side guardrails (file scope, allowlisted fields and aggregations).
- Evaluation set v1: 30 questions with independently verified answers.
- Flagged blocks highlighted in the log view, using mock data until the endpoint existed.
- Fixes for uploads that aren't valid UTF-8 and for trailing newlines in `raw`.
- Training lint and tests added to CI (#93).
- The DeepLog-style LSTM was trained and published: test F1 0.897 on hdfs_v1 and 0.840 on hdfs_v2. Its issue closed in Sprint 3.

**Measured results.** The LSTM did not beat the lookup rule on either split (0.990 and 0.978). The team kept the lookup rule as the app's model ([results](../results.md)).

**Carried over to Sprint 3.** Backend scoring (#62), the anomalies endpoint (#63), the anomaly tests (#65), the answer step (#68), the ask endpoint (#69), the evaluation runner (#70), the question box (#71) and its tests (#72). The LSTM issue (#61) also closed in Sprint 3.

**What we changed for Sprint 3.**

- Planning recorded an owner and an hour estimate for every issue (#116), and sized carry-over together with new work.
- The course's graded task workflow was adopted (PR #124): a task file committed alone first, and `-base` and `-done` tags.
- A frontend test runner was added, so frontend work could be tested in CI.
