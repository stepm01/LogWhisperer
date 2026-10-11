# LogWhisperer

**Ask your logs what went wrong.**

A web app that reads system logs, spots what went wrong, and answers questions about it in plain English.

CSE 115A, UC Santa Cruz, Fall 2026.

## What it does

1. **Finds the weird stuff.** A model we train flags unusual activity in the logs.
2. **Answers questions in plain English.** Ask "what errors happened between 2 and 3 pm?" and get an answer with the log lines that prove it.
3. **Shows it on a dashboard.** Charts of what went wrong and when.

We use real public log data (HDFS and BGL from [Loghub](https://github.com/logpai/loghub)) and measure accuracy on a test set of questions with known answers.

## Team

| Name | Role |
|---|---|
| Stepan | Product Owner (whole project) |
| | Scrum Master, Sprint 1 |
| | Scrum Master, Sprint 2 |
| | Scrum Master, Sprint 3 |
| | Scrum Master, Sprint 4 |

## How we work

- Four two-week sprints, one release at the end of the quarter.
- Product backlog = GitHub issues labeled `user-story`, prioritized with `must` / `should` / `could` / `wont`.
- Sprint plan = issues labeled `sprint-N`. Tasks are tracked on the Scrum board (To Do / In Progress / Done, plus `blocked`).
- Every change goes through a pull request reviewed by a teammate. The PR template holds our task Definition of Done.
- Team rules: `docs/working-agreements.md` (written in Sprint 1, see #13).

## Release plan (draft, to be confirmed in planning poker)

| Sprint | Stories | Points |
|---|---|---|
| 1 | #1 Upload and browse logs, #2 Filter logs, plus setup #11–#17 | 8 |
| 2 | #3 Anomaly flags, #4 Plain-English questions | 16 |
| 3 | #5 Errors over time, #6 Accuracy, #7 Root-cause summary | 15 |
| 4 | #8 Second log format, #9 Custom charts, #10 Fine-tuned model | 21 |

## Out of scope for this release

Live streaming logs, user accounts, and alerting.

## Tech

Python, FastAPI, OpenSearch, PyTorch, React, an LLM API.
