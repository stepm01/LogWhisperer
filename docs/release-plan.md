# Release plan: LogWhisperer v1.0

**Planned release date:** Tuesday, December 1, 2026, the end of Sprint 4 (first planned for Sunday, November 29). Not published yet.
**Product Owner:** Stepan (@stepm01)
**Release owner:** Austin (@austinlien), tracked in [#155](https://github.com/stepm01/LogWhisperer/issues/155)

## Release goal

An on-call engineer can upload a system log (HDFS or BGL), browse and filter it, see which blocks or nodes our model flags as unusual and when, ask questions in plain English and get answers with the supporting lines, get a cited explanation of a flagged block, and check how accurate the system is.

## Plan by sprint

The plan was set at the start of the project (README roadmap) and adjusted in each sprint's planning. Points are from planning poker.

| Sprint | Planned stories | Points | What actually happened |
|---|---|---|---|
| 1 | 1 Upload and browse, 2 Filter; project setup | 8 | Both accepted ([report](sprints/sprint-1.md)) |
| 2 | 3 Unusual sequences flagged, 4 Ask in plain English | 16 | Groundwork done; both stories carried over ([report](sprints/sprint-2.md)) |
| 3 | 3, 4 (carry-over); 5 Errors and anomalies over time, 6 Accuracy, 7 Root-cause summary | 31 | 3 and 4 accepted; 5–7 carried over ([report](sprints/sprint-3.md)) |
| 4 | 5–7 (carry-over); 8 Second log format, 9 Custom charts, 10 Fine-tuned model | 36 | 5–8 accepted on Nov 29, 10 on Nov 30; 9 in progress ([report](sprints/sprint-4.md)) |

Total backlog for the release: 10 stories, 60 points.

## Priorities and cut order

| Priority | Stories |
|---|---|
| Must | 1, 2, 3, 4, 5 |
| Should | 6, 7, 8 |
| Could | 9, 10 |

If time runs short, **cut Story 10 first, then Story 9** ([decisions.md §1](decisions.md)). **November 25 plan:** Story 9 would ship partially (line or bar and bucket size in #186), with group by and saved choices moved to the backlog.

**v1.0 scope as of November 29:** Sprint 4 runs until Tuesday, December 1, so Stories 9 and 10 continue. #147 (group by) and #149 (keep chart choices) are assigned again. Nothing from Story 9 is shipped until #186 merges and is checked on a new release candidate. For Story 10, the model selector is merged (#187) and serving our model is in review (#192); the comparison on the evaluation set (#154) is running. A story that isn't finished and accepted by then is listed as not shipped in the release summary.

**Update November 30:** Story 10 was accepted after #182 (fine-tune) and #192 (serve our model) merged; the comparison is in [results](results.md#our-model-vs-the-api-model) (#193). The release candidate is now `main` at `f0a0580`, where all 11 system test scenarios pass ([test report](test-report.md#system-test-scenarios-on-the-release-candidate)). Story 9's backend grouping (#195) is merged and was tested there; its chart controls (#186, in review) and saved chart choices (#149, not started) are still pending, so Story 9 is partial unless both merge and it is accepted.

**Update November 30, evening:** #186 (bucket size, lines or bars, flagged strip) merged. The new candidate `main` at `86f8e2a` passed system test scenario 12 and every unit test. Story 9 now meets 2 of 4 criteria; saved chart choices (#149) are still open.

**Update December 2:** #149 merged on December 1 and Story 9 was closed on December 2. The branch `release/v1.0` and tag `v1.0` were created on `main` at `2cbd96e` (CI green) and the [GitHub release](https://github.com/stepm01/LogWhisperer/releases/tag/v1.0) was published.

## Release criteria

A release candidate on `main` ships when all of these hold:

1. **Tests pass:** every CI job passes (backend, training, eval and scripts, frontend), and no test needs OpenSearch or an API key ([test plan](test-plan.md)).
2. **Stories:** every story claimed in the release meets its acceptance criteria and the [Definition of Done](working-agreements.md#definition-of-done), and the Product Owner accepts it at the sprint review.
3. **Fresh clone:** someone other than the release owner sets the app up from a clean clone using only the README, and the result is recorded in [release-checklist.md](release-checklist.md).
4. **End to end:** the demo flow in [demo.md](demo.md) works on the release commit with real data (no mocks).
5. **Documents:** the release notes, [release summary](release-summary.md), [test report](test-report.md), sprint plans and reports, and this plan are merged through reviewed pull requests.
6. **No secrets, datasets or model files** are in Git.

## Schedule for release week

| Day | Plan |
|---|---|
| Wed Nov 25 | Last stand-up before Thanksgiving; release prep PR opened (#176) |
| Fri Nov 27 | Planned code freeze: only reviewed fixes after this |
| Sat Nov 28 | Documents and slides; merge approved PRs |
| Sun Nov 29 | Review and merge the remaining PRs, final checks on `main`, sprint review with PO acceptance, then the release branch `release/v1.0`, the `v1.0` tag and the GitHub release |

What actually happened: most remaining PRs were reviewed and merged on Sunday, November 29, and Stories 5–8 were accepted that day. Sprint 4 was then extended to Tuesday, December 1 so Stories 9 and 10 can finish, which moves the release branch, tag and GitHub release to that day. See the [Sprint 4 report](sprints/sprint-4.md).

## Release steps

1. Merge the last reviewed PRs into `main` with merge commits, and confirm CI is green on the final commit.
2. Run the final checks in the [test report](test-report.md) on that commit.
3. Sprint review: the Product Owner accepts the stories that meet their criteria and records the result in [sprint-4-scrum.md](sprint-4-scrum.md).
4. Create the branch `release/v1.0` from the accepted `main` commit, and tag the same commit `v1.0`.
5. Publish a GitHub release from `v1.0` with the final [release notes](release-notes.md).
6. Close #155 and record the release URL.

## Out of scope for v1.0

Live log streaming, user accounts, alerting, and any log format other than HDFS and BGL.
