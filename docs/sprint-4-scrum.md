# Sprint 4 Scrum notes and burnup

Stanley is Scrum Master for Sprint 4. Process work is tracked in
[#138](https://github.com/stepm01/LogWhisperer/issues/138); scope, contract and
budget decisions go in the planning issue
[#137](https://github.com/stepm01/LogWhisperer/issues/137). Starter prompts,
who waits on whom and how to start without waiting are in the
[Sprint 4 kickoff guide](sprint-4-kickoff.md).

Sprint 4 ends on **Sunday, November 29, 2026**. It is the last sprint, and it
ends with the project's one release (#155).

The [working agreements](working-agreements.md) apply: stand-ups are Monday,
Wednesday and Friday at 5:00 pm Pacific, about 30 minutes, online with cameras
on. This file gives templates; it doesn't record any meeting until one happens.

## Stand-up calendar

| Date | Stand-up | Note |
|---|---|---|
| Fri Nov 20 | 5:00 pm | Also Sprint 4 planning (#137): plan for about 60 minutes |
| Mon Nov 23 | 5:00 pm | |
| Wed Nov 25 | 5:00 pm | Last stand-up before Thanksgiving |
| Fri Nov 27 | 5:00 pm | Day after Thanksgiving: confirm in planning whether it's live or written in Slack |
| Mon Nov 30 | 5:00 pm | Added after the release slipped to Tue Dec 1 |
| Mon Nov 30 | after the stand-up | Sprint review (demo to the Product Owner) and retrospective, brought forward from Tue Dec 1 |

## After each stand-up

1. Record progress, the next issue and blockers, with issue and PR links.
2. Update the [project board](https://github.com/users/stepm01/projects/5):
   Sprint 4 → In progress → In review → Done. Draft PRs stay In progress.
   Put the `blocked` label on stuck issues and write what unblocks them.
3. Record scope changes in #137 before changing the burnup scope. Committed
   issues belong to the **Sprint 4** milestone; an issue added to scope moves
   there too.
4. Add a row to [sprint-4-burnup.csv](sprint-4-burnup.csv) from what GitHub
   shows at that moment.

Copy this for each stand-up and fill it in during the meeting:

```text
Date/time (Pacific): <actual meeting time>
Facilitator: Stanley
Attendance: <who was there>

Person | Done since last stand-up (links) | Next issue | Blocked on (who, what)
Gantamir | | |
Austin | | |
Andre | | |
Stanley | | |
Stepan | | |

Waiting handoffs: <issue/PR, who it's waiting on, what they need to do>
Scope changes: <#137 link, or "none">
Actions: <action, owner, by when>
Burnup: <date, scope items, completed items>
```

## Stand-up records

The four stand-ups below were held at the times in
[working-agreements.md](working-agreements.md) (Monday, Wednesday and Friday at
5:00 pm Pacific). Friday 2026-11-20 doubled as Sprint 4 planning and its
outcome is recorded in
[#137](https://github.com/stepm01/LogWhisperer/issues/137), so the records here
start with the first stand-up after it. **Notes were not taken in the
meetings.** These records were
reconstructed on 2026-11-30 from the repository's merge history, so every
progress line below cites the pull request that evidences it and nothing is
recorded that GitHub does not show. Attendance was not captured at the time and
is not reconstructed here. Treat the progress columns as accurate and the
meeting-room detail as absent.

```text
Date/time (Pacific): Monday 2026-11-23, 5:00 pm
Facilitator: Stanley
Attendance: not captured

Person | Done since last stand-up (links) | Next issue | Blocked on (who, what)
Gantamir | US-5-T-6 flagged counts per histogram bucket (PR #169); BGL demo sample script (PR #177); CI lint and tests for eval/ and scripts/ (PR #178) | US-8-T-4 | none recorded
Austin | US-5-T-4 filter lines by selecting a timeline range (PR #166) | US-8-T-2 | none recorded
Andre | Spike 5 BGL grouping and event matching (PR #163); US-8-T-1 BGL line parser (PR #172); US-5-T-5 timeline tests and benchmark (PR #179) | US-7-T-3 | none recorded
Stanley | US-10-T-5 our-model vs API-model comparison (PR #168) | US-8-T-5 | none recorded
Stepan | US-4-T-8 answers from totals with supporting lines (PR #162) | US-6-T-6 | none recorded

Waiting handoffs: Story 8 work depends on Andre's parser (PR #172) and Spike 5
  grouping decision (PR #163), both merged before this meeting, so the BGL
  tasks are unblocked. Merged just before Friday's planning meeting, so not
  counted again here: Stanley's planning and tracking docs (PR #160) and
  US-10-T-1 training pairs (PR #164), and Austin's US-5-T-3 timeline (PR #165).
Scope changes: +1, #161 (US-4-T-8) added by the Product Owner on 2026-11-20.
Actions: fine-tuning budget cap still unagreed in docs/results.md, owner the
  Product Owner.
Burnup: 2026-11-23, 23 scope items, 10 completed.
```

```text
Date/time (Pacific): Wednesday 2026-11-25, 5:00 pm
Facilitator: Stanley
Attendance: not captured

Person | Done since last stand-up (links) | Next issue | Blocked on (who, what)
Gantamir | nothing merged since Monday | US-8-T-4 | none recorded
Austin | US-8-T-2 canonical event IDs for BGL messages (PR #175) | US-10-T-4 | none recorded
Andre | nothing merged since Monday | US-7-T-3 | none recorded
Stanley | nothing merged since Monday | US-8-T-5 | PR #180 awaiting re-review
Stepan | nothing merged since Monday | US-6-T-6 | PRs #171, #173, #174 awaiting re-review

Waiting handoffs: four pull requests are waiting on re-review after one batch of
  change requests on 2026-11-24: #171, #173, #174, #180.
Scope changes: +1, #184 (Task 8.6, lookup rule v2 for BGL) added to the
  milestone by the Product Owner this afternoon; PR #185 open.
Actions: clear the re-review queue before the holiday; seven in-scope issues
  still have no pull request (#105, #109, #115, #126, #145, #152, #153).
Burnup: 2026-11-25, 24 scope items, 11 completed.
```

```text
Date/time (Pacific): Friday 2026-11-27, 5:00 pm
Facilitator: Stanley
Attendance: not captured

Person | Done since last stand-up (links) | Next issue | Blocked on (who, what)
Gantamir | nothing merged over the holiday | US-8-T-4 | none recorded
Austin | nothing merged over the holiday; opened PR #187 (US-10-T-4) as a draft on 11-26 | US-10-T-4 | #152, our fine-tuned query model, not yet merged
Andre | nothing merged over the holiday | US-7-T-3 | none recorded
Stanley | nothing merged over the holiday | US-8-T-5 | PR #180 still awaiting re-review
Stepan | nothing merged over the holiday | US-6-T-6 | PRs #171, #173, #174 still awaiting re-review

Waiting handoffs: the same four pull requests remain unreviewed; Thursday
  2026-11-26 was the Thanksgiving holiday and nothing merged between Tuesday
  and this meeting.
Scope changes: none.
Actions: the Sunday 2026-11-29 release date is at risk with six in-scope issues
  having no pull request (#105, #109, #115, #126, #145, #152). Decide on a
  slip at the next stand-up.
Burnup: 2026-11-26, 24 scope items, 11 completed (no new observation taken
  between 11-26 and this meeting).
```

```text
Date/time (Pacific): Monday 2026-11-30, 5:00 pm
Facilitator: Stanley
Attendance: not captured

Person | Done since last stand-up (links) | Next issue | Blocked on (who, what)
Gantamir | US-8-T-4 score BGL nodes with a BGL model (PR #189); pass ANTHROPIC_API_KEY and LLM_MODEL in Compose (PR #190); US-9-T-1 group histogram counts with group_by (PR #195) | #152, serve our fine-tuned query model | none recorded
Austin | release demo, notes and rehearsal checklist (PR #176); US-10-T-4 choose the query model when asking (PR #187) | US-9-T-3 (#149), keep chart choices while using the app | none recorded
Andre | US-7-T-3 explain flagged blocks with cited lines (PR #188) | #126, show a block's own log lines | none recorded
Stanley | US-8-T-5 BGL levels and unit names on the log screens (PR #180); Sprint 4 burnup observations and review/retrospective agenda (PR #194) | #137 and #138 close-out | none recorded
Stepan | US-6-T-6 Accuracy page (PR #171); accuracy report 61/65 (PR #173); Story 7 hand check of 10 summaries (PR #174); US-8-T-3 chronological BGL split (PR #183); US-8-T-6 lookup rule v2 (PR #185); release documents for v1.0 (PR #191); our-model vs API comparison (PR #193); fine-tuning budget cap (PR #181); US-10-T-2 LoRA fine-tune (PR #182); US-10-T-3 answer with our fine-tuned model (PR #192) | release tag | none recorded

Waiting handoffs: Stories 5, 6, 7 and 8 were accepted by the Product Owner on
  2026-11-29. Story 9 grouping (#195) and Story 10 (#182, #192) merged today.
Scope changes: none. The release slipped from Sunday 2026-11-29 to Tuesday
  2026-12-01 (docs/release-plan.md).
Actions: run the sprint review and retrospective straight after this stand-up
  and record the outcome below, owner Stanley. Remaining
  in scope: #126, #151, #152. Budget cap now recorded in docs/results.md
  ($0 GPU, $5 API), closing the 11-23 action.
Burnup: 2026-11-29, 24 scope items, 21 completed.
```

## Burnup

The unit is **completed issues** from the committed list below, not points or
hours, the same as Sprint 3. Scope is every issue the Product Owner assigned
for Sprint 4, including Sprint 3 work carried over. It leaves out the parent
stories (#8, #9, #10), planning (#137), this process issue (#138) and
unassigned issues.

```text
Carried over from Sprint 3: #99 #100 #101 #105 #109 #114 #115 #143
Story 3:  #126
Story 8:  #139 #140 #141 #142 #144 #145 #146
Story 10: #150 #151 #152 #153 #154
Release:  #155
```

That is 22 issues. Two more were added during the sprint: #161 (US-4-T-8) on
2026-11-20 and #184 (Task 8.6) on 2026-11-25, making 24.

Story 9 (#147, #148, #149) had no owner at planning and the rows up to
2026-11-29 exclude it. It gained owners during the sprint (#147 Gantamir, #148
Stepan, #149 Austin), so the 2026-11-30 row adds all three and the scope
becomes 27. #149 is the only one of them still open.

An issue counts as completed when it is closed as completed after its PR is
merged. Closing it as not planned changes the scope instead. If a completed
issue is reopened, lower the count and say why.

The first row was checked on GitHub on November 19, 2026 at 3:33 pm Pacific:
all 22 issues open. Add rows only after a stand-up or another real check.
Don't fill in days nobody checked.

To chart it, plot `date` across and `scope_items` and `completed_items` as two
lines up the side.

## Sprint review record

Held on Monday 2026-11-30, brought forward from Tuesday 2026-12-01 so the team
could wrap up before the Wednesday 2026-12-02 presentation. Written up on
2026-11-30 from the release documents, the test report and the team's final
presentation rather than from notes taken in the room, in the same way as the
stand-up records above. Every decision below is the one already recorded in
those documents; where a document is the source, it is named.

```text
Review date/time (Pacific): Monday 2026-11-30, 5:00 pm
Participants: all five (Stepan, Gantamir, Andre, Austin, Stanley)
Sprint goal outcome: met. BGL logs work end to end (Story 8, accepted 11-29)
  and the Sprint 3 carry-over is finished (Stories 5, 6 and 7, accepted 11-29).
  All 24 committed issues are closed. Story 10 was accepted on 11-30 and
  Story 9, a stretch item, is partial.
Demo environment, commit and samples: main brought up with Docker Compose at
  release candidate f0a0580; data/samples/hdfs_demo.log and the BGL demo
  sample. All 11 system test scenarios pass on that candidate
  (docs/test-report.md#system-test-scenarios-on-the-release-candidate).

Flow | Issues | Demo and test evidence | PO decision / what's missing
Timeline and range selection (Story 5) | #99 #100 #101 #143 | PRs #165, #166, #179, #169; scenarios on f0a0580 | Accepted 2026-11-29
Accuracy page (Story 6) | #105 | PR #171, with the 61/65 accuracy report in PR #173 | Accepted 2026-11-29
Explain this block (Story 7) | #109 | PR #188, with the hand check of 10 root-cause summaries in PR #174 | Accepted 2026-11-29
Block filtering (Story 3) | #126 | PR for #126 merged this sprint | Story 3 was accepted in Sprint 3; this closes its last carry-over task
BGL logs (Story 8) | #139 #140 #141 #142 #144 #145 #146 | PRs #163, #172, #175, #177, #180, #183, #185, #189; detector scores in docs/results.md | Accepted 2026-11-29
Our fine-tuned model (Story 10) | #150 #151 #152 #153 #154 | PRs #164, #182, #187, #192, #193; comparison in docs/results.md#our-model-vs-the-api-model | Accepted 2026-11-30
CI and settings | #114 #115 | PRs #178, #190 | Closed; CI green on the candidate
Release | #155 | PRs #176, #191, #196; candidate f0a0580, 11 of 11 scenarios pass | Ship v1.0 on Tuesday 2026-12-01 as planned (docs/release-plan.md); not published at the time of this review

Unfinished work: Story 9 (custom charts) is partial. #147 (group by, backend)
  merged in PR #195 and #148 (chart controls) in PR #186; #149 (keep chart
  choices while using the app, Austin) was never started and has no branch or
  task file. Story 9 is a stretch item that the Sprint 4 plan did not commit.
  Per docs/release-summary.md, anything from Story 9 not finished and accepted
  goes to the product backlog as a Could.
  PO decision: Story 9 is accepted as partial and shipped as the grouping API;
  its remaining chart work carries to the product backlog as a Could
  (docs/release-summary.md, product backlog table).
Measured results: docs/results.md - detector lookup rule v1 and v2 on HDFS and
  BGL splits, the DeepLog-style LSTM comparison, and our fine-tuned query model
  against the API model.
```

A story is done only when every acceptance criterion in its issue passes and
the Definition of Done in the working agreements is met.

## Retrospective record

Held on Monday 2026-11-30, immediately after the review. The seven measured
facts it was built on are in
[sprint-4-review-retro.md](sprint-4-review-retro.md). The team's conclusions
below are the keep/stop/start the team agreed for the final presentation, which
is the project's retrospective in the team's own words. Owners are recorded by
role, because the project ends with this sprint and these carry to whoever holds
the role next rather than to a named person for the rest of Sprint 4.

```text
Retrospective date/time (Pacific): Monday 2026-11-30, 5:30 pm
Participants: all five
What helped:
  - Agreeing contracts before writing code. AGENTS.md pinned the schemas, API
    shapes and error messages first, so people built against mocks instead of
    waiting on each other.
  - Measuring before choosing. Every model run is recorded in docs/results.md,
    and the numbers are why we dropped the LSTM (#112) and redesigned the first
    BGL rule (#184).
  - Building against mocks rather than waiting for a teammate's merge.
What slowed us down:
  - Work piling up at the end. Eleven pull requests merged on 2026-11-29, and
    the sprint ran two days past its first release date.
  - Uneven review. 31 of 86 merged pull requests have a recorded approval (36%),
    against a working agreement that nobody merges without one, and one person
    wrote 64% of all reviews.
  - Stories carrying over three sprints in a row.
  - Ceremonies going unrecorded. No stand-up was written down while it happened
    in any of the four sprints, and this is the project's first review and
    retrospective on record.

Improvement | Owner | Next action
Record stand-ups and the burnup every week | the sprint's Scrum Master | Write the note in the meeting itself, not afterwards; add a burnup row the same day
Review daily, spread across all five | the whole team | Each person takes one open pull request a day; no merge without a recorded approval
Check that training data covers every question type | the owner of the model task | Compare the training set against the evaluation set's answer types before fine-tuning; our model answered 0 of 12 "when" questions because its pairs had none
```
