# Sprint 3 Scrum notes and burnup

Austin is Scrum Master. Track ongoing process work in
[#123](https://github.com/stepm01/LogWhisperer/issues/123); use
[#116](https://github.com/stepm01/LogWhisperer/issues/116) for accepted allocation,
scope and contract decisions. Start/end dates remain unconfirmed.

The existing [working agreements](working-agreements.md) apply: stand-ups are
Monday, Wednesday and Friday at 5:00 pm Pacific, about 30 minutes, online with
cameras on. This guide supplies recording templates; it does not change those
agreements or claim any meeting has taken place.

## After each stand-up

1. Record actual progress, the next task and blockers with issue/PR links.
2. Check the [project board](https://github.com/users/stepm01/projects/5).
   Use Sprint 3 → In progress → In review → Done. Keep draft work In progress.
   Set the existing `blocked` label when appropriate and record what unblocks it.
3. Record accepted scope changes in #116 before updating the burnup scope line.
   Existing estimates describe planned work; record remaining estimates separately
   if the owner supplies them. Keep actual hours distinct from estimates.
4. Append the dated implementation counts to [sprint-3-burnup.csv](sprint-3-burnup.csv).
   Refresh the chart or sheet used by the team from those observations.

Use the following template for each real meeting. Replace the placeholders
when the meeting happens; this is not an attendance or progress record.

```text
Date/time (Pacific): <actual meeting time>
Facilitator: <name>
Attendance: <actual attendance>

Person | Progress since last stand-up (evidence) | Next issue | Blocker / needed handoff
Austin | <issue/PR and result> | <issue> | <blocker, owner and next action>
Gantamir | <issue/PR and result> | <issue> | <blocker, owner and next action>
Stanley | <issue/PR and result> | <issue> | <blocker, owner and next action>
Andre | <issue/PR and result> | <issue> | <blocker, owner and next action>
Stepan | <issue/PR and result> | <issue> | <blocker, owner and next action>

Review/contract handoffs: <issue/PR, requested action and owner>
Accepted scope changes: <#116 decision link, or the observed absence of a change>
Next actions: <action, owner and agreed follow-up>
Burnup observation: <date, committed implementation issues, completed issues>
```

## Burnup definition

The initial unit is **completed implementation issues**, not story points or
hours. The original allocation had 20 unique implementation issues. Austin's
accepted #125 prerequisite adds one, making the current scope 21 in #116:

```text
#61 #62 #63 #65 #68 #69 #70 #71 #72 #87
#97 #98 #99 #100 #101 #102 #104 #113 #114 #115
#125
```

Count #87 once even though two people and two PRs contribute to it. Exclude
parent stories, planning #116 and process #123 from implementation totals.
#103 and #105–#112 are excluded until a new scope decision accepts them.

On November 18, 2026, GitHub showed all 20 issues open: the initial CSV records
20 scope items and 0 completed items as a setup observation. It is not the
sprint's start date and does not imply no work has been done. Approved PRs,
partial implementations and draft PRs are still incomplete issues.

A later check on the same date records the accepted #125 scope addition and
4 completed issues: #61, #63, #68 and #87, all closed as completed after their
PRs merged. Preserve the initial observation; neither row invents sprint dates.
The subsequent observation reaches 6 completed after #62 / PR #117 and
#104 / PR #132 merged during the update; scope remains 21. These are ordered
checks on the same day, not records of meetings or estimates of work hours.

After each stand-up, count the same explicit scope list. Count an issue as
completed only when it is closed as completed and the required work/review is
done; closing an issue as cancelled or not planned changes scope instead.
If a completed issue is reopened, correct the completed count and explain why.

Import the CSV into the team's sheet/chart tool. Plot `date` horizontally and
`scope_items` and `completed_items` as separate cumulative lines vertically.
The rows supply observed snapshots; add observations after meetings or verified checks
instead of constructing past progress. Record every accepted scope change in
`notes` with its #116 decision link. Leave dates between observations unfilled
unless they were actually checked.

## Sprint review record

Record this after the team demonstrates the implemented work to the PO:

```text
Review date/time (Pacific): <confirmed meeting time>
Participants: <actual attendance>
Sprint goal outcome: <evidence-based assessment>
Demo environment, commit and sample: <actual values>

Flow | Issues | Demonstration and test evidence | PO acceptance / remaining gap
Anomaly upload and browsing | #62 #63 #65 #113 | <links/results> | <actual decision>
Question answering | #68 #69 #70 #71 #72 #115 | <links/results> | <actual decision>
Block filtering | #87 | <both PRs and integrated check> | <actual decision>
Timeline and range selection | #97 #98 #99 #100 #101 | <links/results> | <actual decision>
Assigned evaluation/reporting | #102 #104 #114 | <links/results> | <actual decision>

Unfinished work and next-sprint decisions: <issues, remaining effort, PO decision>
Measured results: <links to docs/results.md and actual run evidence>
```

Story completion follows each story's unchanged acceptance criteria and the
working agreements' Definition of Done. The assigned Story 6 subset alone
does not complete the whole story. Distinguish model candidates evaluated
from the model actually configured in the app.

## Retrospective record

Use this after the sprint, preserving the team's actual observations:

```text
Retrospective date/time (Pacific): <confirmed meeting time>
What helped: <specific observations>
What slowed us down: <specific observations and examples>

Improvement | Owner | Agreed next action | Follow-up evidence
<team decision> | <accepted owner> | <small concrete action> | <issue or later result>
```

Create follow-up issues only for actions the team accepts. Keep agreements,
dates, attendance, results and owners unfilled until they are known.
