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
| Sat Nov 28 / Sun Nov 29 | to be set in planning | Sprint review (demo to the Product Owner) and retrospective |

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

That is 22 issues. Story 9 (#147, #148, #149) has no owner yet and is not in
scope; if planning assigns it, add it and note the #137 decision.

An issue counts as completed when it is closed as completed after its PR is
merged. Closing it as not planned changes the scope instead. If a completed
issue is reopened, lower the count and say why.

The first row was checked on GitHub on November 19, 2026 at 3:33 pm Pacific:
all 22 issues open. Add rows only after a stand-up or another real check.
Don't fill in days nobody checked.

To chart it, plot `date` across and `scope_items` and `completed_items` as two
lines up the side.

## Sprint review record

Fill this in after the team demos the release to the Product Owner:

```text
Review date/time (Pacific):
Participants:
Sprint goal outcome:
Demo environment, commit and samples:

Flow | Issues | Demo and test evidence | PO decision / what's missing
Timeline and range selection (Story 5) | #99 #100 #101 #143 | |
Accuracy page (Story 6) | #105 | |
Explain this block (Story 7) | #109 | |
Block filtering (Story 3) | #126 | |
BGL logs (Story 8) | #139 #140 #141 #142 #144 #145 #146 | |
Our fine-tuned model (Story 10) | #150 #151 #152 #153 #154 | |
CI and settings | #114 #115 | |
Release | #155 | |

Unfinished work: <issues and what's left>
Measured results: <links to docs/results.md rows>
```

A story is done only when every acceptance criterion in its issue passes and
the Definition of Done in the working agreements is met.

## Retrospective record

Fill this in after the retrospective:

```text
Retrospective date/time (Pacific):
What helped:
What slowed us down:

Improvement | Owner | Next action
```
