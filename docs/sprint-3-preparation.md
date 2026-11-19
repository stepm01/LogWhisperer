# Sprint 3 preparation: earlier-sprint materials audit

This audit compares the tracked repository and the Sprint 1/#36 and Sprint 2/#73
planning/process issues as checked November 18, 2026. It records reusable setup
and the Sprint 3 equivalents added under [#116](https://github.com/stepm01/LogWhisperer/issues/116).
It does not claim that prior meetings, sprint reviews or burnup histories were
recorded when those artifacts were not found.

| Earlier material | Sprint 3 equivalent or continuing resource |
|---|---|
| [Sprint 1 kickoff](sprint-1-kickoff.md) and [Sprint 2 kickoff](sprint-2-kickoff.md), with shared and personal agent prompts | [Sprint 3 kickoff](sprint-3-kickoff.md), including a shared prompt, all five teammates' prompts, dependencies and review handoffs |
| Sprint 2 planning issue #73 | Existing [Sprint 3 planning #116](https://github.com/stepm01/LogWhisperer/issues/116); accepted owners, capacity, remaining contracts and deferred scope are preserved |
| Sprint-specific assignees, labels, milestones and project-board column | Existing Sprint 3 assignees, `sprint-3` label, milestone and project column; current progress remains on the live board |
| Sprint 1 process issue #36: board, burnup and stand-ups | [Sprint 3 process #123](https://github.com/stepm01/LogWhisperer/issues/123), [recording templates](sprint-3-scrum.md) and [burnup CSV](sprint-3-burnup.csv), within Austin's existing Scrum allowance |
| Current-sprint instructions in [AGENTS.md](../AGENTS.md) and onboarding links in [README.md](../README.md) | Updated to the confirmed Sprint 3 allocation in PR #122; [CLAUDE.md](../CLAUDE.md) continues to import the shared agent rules |
| Team working agreements from #13 | Reuse [working-agreements.md](working-agreements.md), including meeting times and Definition of Done; a sprint change does not create a second agreement |
| Shared task/story templates and PR checklist | Reuse [.github/ISSUE_TEMPLATE/task.md](../.github/ISSUE_TEMPLATE/task.md), [user-story.md](../.github/ISSUE_TEMPLATE/user-story.md) and [pull_request_template.md](../.github/pull_request_template.md); they already support any sprint |
| Sprint 1 Docker/backend/frontend/CI foundations | Reuse [docker-compose.yml](../docker-compose.yml), [README.md](../README.md) and [ci.yml](../.github/workflows/ci.yml); Gantamir owns #114/#115 for evaluation/scripts CI and environment additions. Austin now owns Sprint 3 #125 (Setup 12, 2 ideal hours) for Vitest/React Testing Library/jsdom and frontend CI tests; merge its separate PR before dependent frontend course work |
| Course task workflow adopted in PR #124 | Reuse [AGENTS.md](../AGENTS.md#course-tasks-graded-every-sprint) and [task template](task-template.md); use a spec-only first commit and immutable base tag before each new graded task. Infrastructure #125 is not graded; #99 / US-5-T-3 remains Sprint 3 |
| Sprint 1 HDFS sample and Sprint 2 whole-block demo data | Reuse [scripts/README.md](../scripts/README.md) and [make_demo_sample.py](../scripts/make_demo_sample.py); datasets and generated samples remain outside Git |
| Sprint 2 model accounts, fixed splits and training workflow | Reuse [training/README.md](../training/README.md), [split documentation](../training/splits/README.md) and existing model PRs; #112 model switching remains outside committed scope |
| Sprint 2 verified QA data and evaluation runner | Reuse [eval/README.md](../eval/README.md), the fixed v1 questions/verifier and PR #91 after its fixes; #102/#104 extend evaluation as assigned, while #103 remains pending |
| Shared results and decision records | Continue [results.md](results.md) with actual measurements and [decisions.md](decisions.md) with real team decisions; keep historical results and approved contracts intact |

The earlier tracked materials did not include completed standalone sprint review
or retrospective records. Sprint 3's Scrum guide provides blank recording
templates so the team can capture those meetings when they occur. Dates,
attendance, PO acceptance, retrospective decisions and past progress are not
pre-filled.

## Readiness checklist

- [x] Shared and personal kickoff prompts exist for all five teammates.
- [x] Current-sprint guide and README link point to Sprint 3 in PR #122.
- [x] #116 and the existing Sprint 3 milestone/board remain the allocation source.
- [x] Ongoing Scrum work has issue #123 without adding a second hours allowance.
- [x] Burnup preserves its initial observation and adds verified snapshots after #125's acceptance; latest is 21 scope / 6 completed after #117/#132 merged.
- [x] Stand-up, review and retrospective templates are available for future records.
- [x] Reusable agreements, templates, infrastructure, data and model guides are linked.
- [x] #125 moved to Sprint 3, assigned to Austin, with its extra 2 ideal hours recorded separately from actual time.
- [ ] Review and merge #125's separate frontend runner [PR #134](https://github.com/stepm01/LogWhisperer/pull/134) before dependent frontend course tasks.
- [ ] PR #122 is reviewed and merged so the new instructions reach `main`.
- [ ] Owners agree the remaining histogram and ask contracts in #97/#98/#69; report consumers reuse the merged #104 format.
- [ ] Sprint start/end dates and any remaining estimate decisions are confirmed by the team.

Carry-over code review and integration continue in their owning PRs and issues;
this preparation work does not mark them complete.
