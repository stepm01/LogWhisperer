# Sprint 1: plan and report

| | |
|---|---|
| **Sprint goal** | Upload, browse and filter real logs; set up the project |
| **Scrum Master** | Gantamir (@Gantaaa) |
| **Product Owner** | Stepan (@stepm01) |
| **Stories** | Story 1: upload a log file and browse it (5 pts); Story 2: filter logs by keyword, level and time (3 pts) |
| **GitHub activity** | Issues closed October 19 – October 28, 2026 (formal start and end dates were not recorded) |
| **Planning sources** | [Sprint 1 kickoff guide](../sprint-1-kickoff.md), process issue [#36](https://github.com/stepm01/LogWhisperer/issues/36), milestone "Sprint 1" |

## Sprint plan

**Approach.** Contracts first. `AGENTS.md` fixed the data schemas, the OpenSearch index and the HTTP API before anyone wrote code, so the frontend could build against mocks while the backend was built. Four time-boxed spikes ran next to the stories to prepare Sprint 2.

**Planned work.**

- **Story 1:** HDFS line parser, upload endpoint with file checks, bulk indexing into OpenSearch, paginated logs endpoint, upload page, log table, parser and upload tests, the 100,000-line load check, and switching the frontend from mocks to the real backend.
- **Story 2:** filters by keyword, level and time range, filter tests, filter bar, result count and empty state.
- **Setup:** FastAPI and React skeletons, Docker Compose with OpenSearch, CI on every pull request, the HDFS sample, working agreements, and the Scrum board with a burnup chart.
- **Spikes:** OpenSearch (4 h), the Drain parser (4 h), an LLM turning a question into an OpenSearch query (4 h), and a baseline anomaly detector (6 h).

**Capacity.** Task estimates add up to 47 ideal hours, plus 18 hours of spikes, so about 65 hours for five people.

| Issue | Item | Owner | Estimate | Status (checked Nov 29) |
|---|---|---|---|---|
| #11 | Setup 1 – Project skeleton (FastAPI, React, Docker Compose) | Gantamir | — | Done 2026-10-27 |
| #12 | Setup 2 – CI with GitHub Actions | Gantamir | — | Done 2026-10-27 |
| #13 | Setup 3 – Team working agreements | Stepan | — | Done 2026-10-24 |
| #14 | Spike 1 – Run OpenSearch and index sample logs | Austin | — | Done 2026-10-23 |
| #15 | Spike 2 – Try the Drain log parser on HDFS | Andre | — | Done 2026-10-21 |
| #16 | Spike 3 – LLM turns a question into an OpenSearch query | Stepan | — | Done 2026-10-24 |
| #17 | Spike 4 – Colab notebook for a baseline anomaly detector | Stepan | — | Done 2026-10-24 |
| #20 | Setup 1.1 – Backend skeleton: FastAPI app with health endpoint | Andre | 2 h | Done 2026-10-19 |
| #21 | Setup 1.2 – Frontend skeleton: React + TypeScript with Vite | Stanley | 2 h | Done 2026-10-21 |
| #22 | Setup 1.3 – Docker Compose: backend, frontend and OpenSearch | Gantamir | 3 h | Done 2026-10-27 |
| #23 | Setup 4 – Download HDFS data and cut a 100,000-line sample | Gantamir | 2 h | Done 2026-10-28 |
| #24 | Task 1.1 – Parse HDFS log lines into fields | Andre | 4 h | Done 2026-10-21 |
| #25 | Task 1.2 – Upload endpoint with file checks | Andre | 3 h | Done 2026-10-24 |
| #26 | Task 1.3 – Tests for parser and upload | Andre | 3 h | Done 2026-10-27 |
| #27 | Task 1.4 – Bulk index parsed logs into OpenSearch | Austin | 3 h | Done 2026-10-23 |
| #28 | Task 1.5 – Paginated logs endpoint | Austin | 2 h | Done 2026-10-23 |
| #29 | Task 1.6 – Upload page | Stanley | 4 h | Done 2026-10-21 |
| #30 | Task 1.7 – Log table with pages | Stanley | 4 h | Done 2026-10-23 |
| #31 | Task 1.8 – Check 100,000 lines load in under 60 seconds | Gantamir | 1 h | Done 2026-10-28 |
| #32 | Task 2.1 – Filter logs by keyword, level and time range | Austin | 4 h | Done 2026-10-27 |
| #33 | Task 2.2 – Tests for filters | Austin | 2 h | Done 2026-10-28 |
| #34 | Task 2.3 – Filter bar | Stanley | 4 h | Done 2026-10-23 |
| #35 | Task 2.4 – Result count and empty state | Stanley | 1 h | Done 2026-10-23 |
| #36 | Setup 5 – Scrum board, burnup chart and stand-ups | Gantamir | 3 h | Done 2026-10-28 |
| #54 | Task 1.9 – Switch the frontend from mocks to the real backend | Stanley | 2 h | Done 2026-10-27 |

## Sprint report

**Outcome: sprint goal met.** All 25 planned items and both stories closed by October 28.

**Delivered.**

- Upload `.log` and `.txt` files of up to 200 MB. Lines are parsed into timestamp, level, component and message; unparsed lines are kept as raw text.
- `GET /api/logs` with pagination, keyword search, level and time filters, and combined filters. The page shows the result count and an empty state.
- Docker Compose (backend, frontend, OpenSearch) and GitHub Actions CI on every pull request.
- [Working agreements](../working-agreements.md), with the Definition of Done for tasks and stories and the code style.

**Spike findings that changed later sprints.**

- **Baseline detector (#17):** a simple "unseen count vector" lookup rule scored test F1 0.990 on HDFS, against 0.686 for Isolation Forest. Story 3's bar became "beat the lookup rule".
- **LLM query (#16):** Claude Haiku turned 5 of 5 test questions into correct OpenSearch queries, at $0.025 per 100 questions. This set the approach for Story 4.
- **Drain (#15):** recorded in `spikes/15-drain/FINDINGS.md`. The production parser stayed regex-based.

**Accepted stories.** Story 1 and Story 2, both closed October 28.

**Carried over.** None past the sprint. At Sprint 2 planning on October 27, ten setup and test items were still open (Docker Compose, CI, filter tests and the mock switch); all ten closed by October 28.

**What we took into Sprint 2.** Keep shared contracts in `AGENTS.md` and mock them, since it let four people start on day one. Use the lookup rule as the baseline to beat.
