# Sprint 4 plan

Stanley (Scrum Master) wrote this from the Product Owner's assignments in the
Sprint 4 issues. Planning (#137) confirms or changes it on **Friday, November
20**. Anything marked *proposed* is not agreed until then. Stand-up notes and
the burnup are in [sprint-4-scrum.md](sprint-4-scrum.md).

## Goal

Ship the release (#155) by **Sunday, November 29** with BGL logs working end to
end (Story 8), and finish the Sprint 3 work carried over (Stories 5, 6 and 7).
Story 10 (our fine-tuned model) is next. If we run short, the cut order in
`docs/decisions.md` §1 applies: Story 10 first, then Story 9.

## The rule for this sprint: don't wait on a merge

Ten days, with Thanksgiving in the middle, isn't enough for chains of six
people each waiting for the last one's merge. So:

1. **Agree the contract first.** The shapes everyone builds against are agreed
   on Friday and written in AGENTS.md: the BGL format and unit names, `model` on
   `/api/ask`, the histogram's flagged count. After that, nobody needs anyone
   else's code to start.
2. **Build against a mock or a small public sample**, then switch to the real
   thing when it merges. That's already how #99, #109 and #153 are written.
3. **Ship a small first version early.** A thin first PR that someone else can
   use (a first batch of training pairs, a parser for the common case) is
   worth more than a complete one on the last day.
4. **Say so at stand-up the moment you're waiting**, with the issue you're
   waiting on. The Scrum Master follows up the same day.

## Who does what, and what to start today

In order, as the Product Owner assigned it. **Bold** issues block someone else,
so they come first.

| Person | Work, in order | Start today without waiting |
|---|---|---|
| Gantamir | **#143** flagged count per histogram bucket → **#139** BGL data and demo sample → #115 LLM settings → #114 eval/scripts CI → #145 score BGL uploads → #152 serve our model | #143, #139, #115 and #114 have no dependencies. #145: write the grouping and storage against a fake model, the way the HDFS scoring tests do. #152: build `model` on `/api/ask` with a fake client (the issue says CI needs no GPU anyway). |
| Austin | #99 timeline chart → #100 drag to filter → #142 BGL event matching → #153 model toggle → #155 release | #99 against a mock of #143's response. #142 on Loghub's public `BGL_2k` file, which has templates. #153 against the #152 contract. #155: start the demo script and release notes skeleton early. |
| Andre | **#140** BGL spike → **#141** BGL parser → #126 a block's lines → #109 Explain this block → #101 timeline tests | #140 and #141 on `BGL_2k` (don't wait for #139). #126 and #109 have no blockers (#108 is merged). #101: write the tests alongside #99, not after it. |
| Stanley (Scrum Master) | #137 planning, #138 board and stand-ups → **#150** training pairs → #146 BGL screens → #154 model comparison | #150: the hand-written pairs and the checker script need no API key. Push a first verified batch by Monday so #151 can do a trial run. #146 against mocked BGL responses once the format contract is agreed. #154: the `--model` option, the table and its tests with a fake asker; only the final runs wait. |
| Stepan (Product Owner) | #105 accuracy page → #144 train the BGL detector → #151 fine-tune | #105 has no blockers. #144: set up the training run on `BGL_2k`, then rerun on #139's split. #151: a trial run on the first batch of #150's pairs, under the budget cap. |

Every person has at least two graded course tasks in this list.

## The three chains and how they're broken

**BGL (Story 8):** #139 data → #140 spike → #141 parser → #142 events → #144
model → #145 scoring → #146 screens. Seven steps across five people.

- #140, #141, #142 and #144 start on `BGL_2k` the same day instead of one
  after another. #139's demo sample is for the final runs and the demo.
- #140 answers its contract question (how a BGL unit is named and stored)
  **by Monday's stand-up**, so #145 and #146 can build against it.
- #145 and #146 build against fakes and switch to the real model and parser
  when they merge.

**Our model (Story 10):** #150 pairs → #151 fine-tune → #152 backend → #153
toggle and #154 comparison.

- #150 ships a first verified batch (the hand-written pairs) early. #151 starts
  on it and retrains when the full set lands.
- #152, #153 and #154 all build against the contract with fakes. Only #154's
  two real runs need the trained model.
- #151 can't spend anything until the budget cap is agreed on Friday.

**Timeline (Story 5):** #143 flagged count → #99 chart → #100 drag → #101
tests. #99 uses a mock of #143's response; #101's tests are written with #99.

## Decided in planning (#137), Friday Nov 20

| # | Decision | Proposed |
|---|---|---|
| 1 | Points for Stories 8, 9 and 10 (planning poker); remove `draft-estimate` | Keep the drafts unless someone objects: 8, 5, 8 |
| 2 | Cut order and Story 9 | Keep §1 (Story 10, then Story 9). Story 9 (#147–#149, 9 h) has no owner: either someone with spare time takes #147 (no dependencies), or it's cut now |
| 3 | BGL line format and the upload's `format` field (#141) | As proposed in #141 |
| 4 | How a BGL unit is grouped and named in `anomalies` (#140) | #140's recommendation, due by Monday |
| 5 | `group_by` on the histogram (#147) | Only if Story 9 stays in |
| 6 | `model` on `/api/ask`; does our model write only the query or the answer too (#152) | Query only, so #154 compares query writing like for like |
| 7 | Fine-tuning budget cap, recorded in `docs/results.md` | A dollar figure the team agrees on, covering GPU time and the API calls #150 makes |
| 8 | Sprint review, retrospective and release dates | Review and retrospective Saturday Nov 28; release (#155) tagged by Sunday Nov 29 |
| 9 | Friday Nov 27 stand-up (day after Thanksgiving) | Written in Slack instead of a call |

Each contract's owner adds it to AGENTS.md in their PR once it's agreed.

## Checkpoints (proposed)

| By | What should be merged or posted |
|---|---|
| Mon Nov 23 | #143, #139 and #115 merged; #140's findings posted; #150's first batch pushed; contracts 3, 4 and 6 in AGENTS.md |
| Wed Nov 25 | #141, #99 and #126 merged; #142 and #144 have first results; #151 trial run done |
| Fri Nov 27 | #142, #144, #145 and #151 merged; every feature PR open |
| Sat Nov 28 | Everything merged; full flow checked on `main` with Docker Compose; sprint review and retrospective |
| Sun Nov 29 | #154's final runs recorded; release tagged (#155) |

If a checkpoint slips, the Scrum Master raises it at the next stand-up, and
the Product Owner decides whether to cut, using the order above.
