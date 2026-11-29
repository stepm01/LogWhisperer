# Sprint 3: plan and report

| | |
|---|---|
| **Sprint goal** | Finish anomaly detection and question answering, then add the timeline |
| **Scrum Master** | Austin (@austinlien) |
| **Product Owner** | Stepan (@stepm01) |
| **Stories** | Stories 3 and 4 (carried over, 8 + 8 pts); Story 5: errors and anomalies over time (5 pts); Story 6: how accurate the system is (5 pts); Story 7: root-cause summary for an anomaly (5 pts) |
| **GitHub activity** | Planning confirmed November 18–19; Sprint 3 items closed November 18 – November 21, 2026 (formal dates were not recorded) |
| **Planning sources** | [Sprint 3 kickoff guide](../sprint-3-kickoff.md), planning issue [#116](https://github.com/stepm01/LogWhisperer/issues/116), [Scrum notes](../sprint-3-scrum.md), [burnup](../sprint-3-burnup.csv) |

## Sprint plan

**Committed scope (#116).** 21 implementation issues: the 20 in the original allocation plus the frontend test runner (#125), which was accepted during planning.

- **Finish Story 3:** score uploads (#62), anomalies endpoint (#63), tests (#65), filter the log table by block (#87), switch the anomaly panel to the real endpoint (#113).
- **Finish Story 4:** answer step (#68), ask endpoint (#69), evaluation runner (#70), question box (#71), tests (#72).
- **Story 5:** histogram endpoint (#97), when flagged blocks happened (#98), timeline chart (#99), drag to filter (#100), timeline tests and speed check (#101).
- **Story 6 subset:** evaluation set v2, questions 31–65 (#102), and one report with question accuracy next to detector F1 (#104).
- **Infrastructure:** eval and scripts tests in CI (#114), language model settings in Compose (#115), frontend test runner (#125).

**Capacity.** The new task estimates totaled 31 ideal hours (33 with #125). Including carry-over, review and coordination, the plan was about 63–70 hours. Stories 6 and 7 beyond the subset (#103, #105–#112) stayed uncommitted until capacity allowed.

**Graded course tasks.** This was the first sprint under the course task workflow. Nine task files are in [`docs/tasks/sprint-3/`](../tasks/sprint-3/).

The table lists the committed issues, then Story 6 and 7 work that was pulled in or decided during the sprint.

| Issue | Item | Owner | Estimate | Status (checked Nov 29) |
|---|---|---|---|---|
| #61 | Task 3.3 – Train a DeepLog-style LSTM on HDFS | Stanley | 8 h | Done 2026-11-19 |
| #62 | Task 3.4 – Score uploaded files for anomalies in the backend | Gantamir | 6 h | Done 2026-11-19 |
| #63 | Task 3.5 – Anomalies endpoint | Austin | 3 h | Done 2026-11-19 |
| #65 | Task 3.7 – Tests for anomaly scoring and endpoint | Stanley | 3 h | Done 2026-11-19 |
| #68 | Task 4.3 – Answer step: run the query and explain the result | Austin | 4 h | Done 2026-11-19 |
| #69 | Task 4.4 – Ask endpoint | Gantamir | 3 h | Done 2026-11-19 |
| #70 | Task 4.5 – Evaluation runner | Stanley | 3 h | Done 2026-11-19 |
| #71 | Task 4.6 – Question box and answer panel | Andre | 5 h | Done 2026-11-19 |
| #72 | Task 4.7 – Tests for the query agent and ask endpoint | Andre | 3 h | Done 2026-11-19 |
| #87 | Task 3.8 – Filter the log table by block | Stanley | 3 h | Done 2026-11-18 |
| #97 | Task 5.1 – Time histogram endpoint | Stepan | 4 h | Done 2026-11-19 |
| #98 | Task 5.2 – When flagged blocks happened | Gantamir | 3 h | Done 2026-11-19 |
| #99 | Task 5.3 – Timeline chart with anomaly markers | Austin | 5 h | Done 2026-11-21 |
| #100 | Task 5.4 – Drag on the timeline to filter the log list | Austin | 3 h | Done 2026-11-23 |
| #101 | Task 5.5 – Tests and a speed check for the timeline | Andre | 3 h | Done 2026-11-23 |
| #102 | Task 6.1 – Evaluation set v2: questions 31–65 | Stepan | 4 h | Done 2026-11-19 |
| #104 | Task 6.3 – One report: question accuracy next to detector F1 | Stanley | 3 h | Done 2026-11-19 |
| #113 | Task 3.10 – Switch the anomaly panel to the real endpoint | Gantamir | 1 h | Done 2026-11-19 |
| #114 | Setup 9 – Run eval/ and scripts/ tests in CI | Gantamir | 1 h | Done 2026-11-23 |
| #115 | Setup 10 – Language model settings in .env.example and Docker Compose | Gantamir | 1 h | Done 2026-11-29 |
| #125 | Setup 12 – Frontend test runner (Vitest + React Testing Library) | Austin | 2 h | Done 2026-11-19 |
| #107 | Task 7.1 – Root-cause summary with cited lines | Stepan | 6 h | Done 2026-11-18 |
| #108 | Task 7.2 – Summary endpoint | Andre | 3 h | Done 2026-11-19 |
| #111 | Task 7.5 – Hand-check summaries on 10 anomalies | Stepan | 2 h | Done 2026-11-28 |
| #103 | Task 6.2 – Evaluation set v2: questions 66–100 | — | 4 h | Closed, not planned |
| #105 | Task 6.4 – Accuracy page in the app | Stepan | 4 h | Closed, not planned |
| #106 | Task 6.5 – End-of-sprint accuracy run | — | 2 h | Closed, not planned |
| #109 | Task 7.3 – "Explain this block" in the Unusual blocks panel | Andre | 4 h | Done 2026-11-29 |
| #110 | Task 7.4 – Tests for summaries and the summary endpoint | — | 3 h | Closed, not planned |
| #112 | Task 3.9 – Use the trained LSTM in the backend's scoring | — | 5 h | Closed, not planned |

## Sprint report

**Outcome: partly met.** Anomaly detection and question answering were finished and accepted. The timeline was started (its backend endpoints merged), but the chart and range selection carried into Sprint 4.

**Delivered.**

- **Story 3, accepted November 21:** every upload is scored by the lookup rule (`lookup-rule-hdfs-v1`). Flagged blocks appear in the Unusual blocks panel with a score, and choosing one filters the log table to its lines.
- **Story 4, accepted November 21:** `POST /api/ask` answers counting and listing questions with the generated query and the supporting log lines, and says "I don't know" when nothing matches. It scored 30/30 on evaluation set v1 (target: at least 28) after US-4-T-8.
- **Story 5 backend:** `GET /api/logs/histogram` and the first and last timestamps of every scored block.
- **Story 6:** 65 verified questions in total, and `python -m eval.report` writes one report with question accuracy next to detector F1.
- **Story 7 backend:** `summarize_block`, which writes at most five sentences that each cite real log lines, and the cached `GET /api/anomalies/{block_id}/summary` endpoint.
- Frontend component tests with Vitest running in CI.

**Burnup (verified GitHub checks, unit = completed implementation issues).**

| Check | Scope | Completed | Note |
|---|---|---|---|
| Nov 18 (setup) | 20 | 0 | Original allocation |
| Nov 18 | 21 | 4 | #125 accepted (+1); #61, #63, #68, #87 closed |
| Nov 18 | 21 | 6 | #62 and #104 closed |
| Nov 19 (from GitHub close dates) | 21 | 16 | Everything but #99, #100, #101, #114, #115 |

**Product Owner decisions.**

- Story 4's accuracy target was set to at least 28 of 30 (November 20).
- Story 6's evaluation set target was lowered from 100 to 65 questions. #103 (questions 66–100) was closed as not planned (November 19–21).
- #106 (end-of-sprint accuracy run) and #110 (separate summary tests) were closed as not planned. Summary tests shipped with #107 and #108 instead.
- #112 (use the LSTM in backend scoring) was closed as not planned because the LSTM scores lower than the lookup rule.

**Carried over to Sprint 4.**

- Timeline chart (#99), drag to filter (#100), timeline tests (#101), flagged count per bucket (#143, new), eval/scripts CI (#114), language model settings in Compose (#115), the accuracy page (#105, later redone as #170) and "Explain this block" (#109).
- Stories 5, 6 and 7 stayed open.

**What we changed for Sprint 4.**

- Sized all carry-over together with the new stories.
- Agreed a cut order in advance: Story 10 first, then Story 9.
- Every person signed up for at least two graded tasks before planning.
