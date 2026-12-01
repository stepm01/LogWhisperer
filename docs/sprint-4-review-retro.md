# Sprint 4 sprint review and retrospective

**When:** held on Monday 2026-11-30, brought forward from Tuesday 2026-12-01 so
the team could wrap up before the Wednesday 2026-12-02 presentation. The record
of what was decided is in
[sprint-4-scrum.md](sprint-4-scrum.md#sprint-review-record).
**Where:** the usual meeting link, cameras on (`docs/working-agreements.md`).
**Who:** all five. Stepan accepts or rejects as Product Owner; Stanley runs both
halves as Scrum Master.
**Length:** 75 minutes.
**Why it matters:** this is the project's **only** sprint review and
retrospective on record. The earlier three sprints have none, so this meeting
is also the whole project's review.

Agenda below so nobody arrives cold. Prep is listed last and takes each person
about ten minutes.

---

## What already happened, and what is left to decide

Stories **5, 6, 7 and 8 were accepted on 2026-11-29**, and the release moved
from Sunday 2026-11-29 to **Tuesday 2026-12-01**
([docs/release-plan.md](release-plan.md)). So this meeting is not a demo of the
whole backlog. It covers the two stories still open, the release decision, and
the retrospective.

Still open in the Sprint 4 milestone: **#126** (a block's lines), **#151**
(fine-tune) and **#152** (serve our model), plus Stories **#9** and **#10** and
the planning issues **#137** and **#138**.

---

## Part 1 — Sprint review (30 min)

Demoed from `main` brought up with Docker Compose, not from a branch and not
from a dev server.

**Before anyone demos (5 min).** Stanley brings `main` up with Docker Compose
and uploads `data/samples/hdfs_demo.log` and the BGL demo sample. If that
fails, the review stops and becomes a working session — there is no point
deciding a release against a build that does not run.

**The two undecided stories (15 min).** Each ends with Stepan saying accepted,
accepted with a noted limit, or not accepted.

| Story | What to show | Who |
|---|---|---|
| #9 Customize dashboard charts | Bucket size, and lines or bars, on the timeline — PR #186 is still open and unreviewed, so this is a decision about whether it ships at all | Stepan |
| #10 Use our fine-tuned model and compare it | The training pairs, the trained model and the comparison numbers. #151 and #152 are open, so this is tooling only, not something a user can switch on | Stanley |

Story 9 was declared **out of scope** at planning (`docs/decisions.md` §1 names
it as the second thing to cut) and was built anyway. Story 10's chain stops at
#152. Both are candidates for the backlog rather than the release notes.

**The release decision (10 min).** Walk the go/no-go list in
[the release plan](release-plan.md) and
[the release checklist](release-checklist.md), and decide whether Austin tags
`v1.0` on Tuesday. For each of the ten stories, agree one word — delivered,
delivered with a named limit, or backlog — and make
[the release notes](release-notes.md) say exactly that and nothing more
generous.

---

## Part 2 — Retrospective (35 min)

Not a blame session and not a round of compliments. The question is what we
would do differently with the same five people and the same eight weeks.

**Format.** Ten minutes writing privately, fifteen discussing, ten deciding.
Everyone writes under three headings: **kept it moving**, **got in the way**,
**change next time**. One point per line, no essays.

**Facts on the table before anyone talks.** These were read from GitHub on
2026-11-29 and are measured, not opinions:

1. **Four sprints, and not one stand-up written down while it happened.** Every
   Scrum Master set up the templates; none of us filled them in during a
   meeting. Sprint 4's notes exist only because they were reconstructed from
   merge history afterwards (docs/sprint-4-scrum.md), which recovers who shipped
   what and loses the thing stand-ups are for: blockers named out loud, on the
   day. Sprints 1 and 2 have no Scrum notes file at all and Sprint 3's is still
   the blank template. The working agreements say "there is no formal penalty
   for missing a stand-up," and that sentence predicted the outcome exactly.
2. **Review coverage: 31 of 86 merged pull requests (36%)**, against a working
   agreement that nobody merges without an approval. Of 42 review events,
   Austin wrote 27 (64%), Stepan 8, Gantamir 5, Andre 2 and Stanley 0.
3. **Stories were handed over three sprints running.** #3 and #4 slid from
   Sprint 2 to Sprint 3; #5, #6 and #7 slid from Sprint 3 and were accepted on
   the original release date; #9 and #10 are unfinished now.
4. **No milestone was ever given a due date**, and all four are still open —
   including Sprints 1, 2 and 3, which have no open issues left at all.
5. **Points were never confirmed.** #137's "Done when" list includes confirming
   estimates and removing the `draft-estimate` label from #8, #9 and #10. That
   never happened, so every point total in this project is still a Product
   Owner draft.
6. **Measurement worked wherever we did it.** Detector F1, question accuracy,
   cost per 100 questions — each produced a fast, correct decision, including
   dropping the LSTM on evidence. The things we did not measure never improved.
7. **Contracts worked.** Five people merged 86 pull requests into one codebase
   with no redesign because `AGENTS.md` pinned the shapes first.

**Output: at most three changes**, each with a name and a trigger — "Stanley
posts the burnup row right after every stand-up", not "we should track better".
Three real changes beat ten aspirations. Write them into this file at the
bottom, and into the slides.

---

## Part 3 — Release day and the hand-off (10 min)

- Who runs the fresh-clone check from the README alone, and by when (Andre,
  assigned in #155; it must not be the author of the release PR).
- Who tags `v1.0` and publishes the release, after acceptance (Austin).
- The backlog list the release notes point at, agreed out loud: the open issues
  above, plus using our model in the app.
- Close the Sprint 1, 2 and 3 milestones — all three have no open issues — and
  close #137 and #138 when this meeting is recorded.
- Slides: sections split across all five, with a deadline before the
  presentation.
- Course bookkeeping, graded separately from the product: everyone submits
  their tasks in the Repo Metrics app. Four of the seven tag problems have been
  fixed since 2026-11-25 (`US-5-T-4-base` now points at `3b61585`, and
  `US-5-T-4-done`, `US-8-T-2-done` and `US-8-T-1-done` exist). Two remain and
  need a decision rather than a command: **`US-3-T-5` and `US-4-T-3` have no
  `-base` tag**, because both tasks were fitted to pull requests that had
  already merged (#121 and #118), with their task files added afterwards by
  #159 and #158. `AGENTS.md` forbids adding a task file to a merged pull
  request and the Repo Metrics app checks that the spec commit comes first, so
  Austin should follow "Fixing mistakes" in the course specification or ask a
  TA which recovery path applies. `US-6-T-4-done` is absent because only that
  task's spec merged (#129) and the work was reissued as #170/`US-6-T-6`;
  that one is probably correct as it stands.

---

## Prep, due before the meeting

**Everyone**, about ten minutes:

- Your three retrospective headings, written down, so the ten minutes of
  writing is a review rather than a blank page.
- The two or three lines Stepan asked for the slides: enjoyed, didn't enjoy,
  lessons learned.
- Your tasks submitted in Repo Metrics, and your tags fixed.

**Stanley:** `main` building under Docker Compose with both demo samples ready;
this agenda circulated Monday; the end-of-sprint burnup row; the go/no-go list
to hand.

**Stepan:** [the release summary](release-summary.md), and your accept or
reject call for Stories 9 and 10.

**Austin:** the release notes drafted, the fresh-clone check scheduled with
Andre, and the tag command ready to run.

---

## Record

Filled in during the meeting.

**Attended:** `<names>`
**Stories accepted:** `<list>`
**Stories not accepted, and why:** `<list>`
**Release decision:** `<go / no-go, and on what condition>`

**Retrospective — kept it moving:** `<points>`
**Retrospective — got in the way:** `<points>`
**The three changes we are making:** `<owner, change, trigger>`
