# Sprint 4 kickoff: starter prompts and handoffs

Ship the release (#155) by **Sunday, November 29, 2026**, with BGL logs working
end to end (Story #8), and finish the Sprint 3 work carried over (Stories #5,
#6 and #7). Story #10 (our fine-tuned model) is next. If we run short, the cut
order in `docs/decisions.md` §1 applies: Story #10 first, then Story #9.

Stanley is Scrum Master and Stepan is Product Owner. Assignments are the
Product Owner's, as posted in the Sprint 4 issues. Planning
([#137](https://github.com/stepm01/LogWhisperer/issues/137)) on **Friday,
November 20** confirms points, contracts, the fine-tuning budget cap and dates;
anything marked *proposed* below isn't agreed until then. Stanley's ongoing
Scrum work is tracked in [#138](https://github.com/stepm01/LogWhisperer/issues/138),
and the [Scrum notes and burnup guide](sprint-4-scrum.md) covers stand-ups,
the sprint review and the retrospective.

Start with the [agent prompts](#starter-prompts), then check
[who starts where](#who-starts-where) and the
[decisions for planning](#decisions-for-planning-friday-nov-20).

## Before you start

1. Update a clean checkout of `main` without discarding existing work.
2. Read AGENTS.md, #137 and your first assigned issue, plus its PR if there is
   one. Check what's already merged before repeating carried-over work.
3. Make sure your coding agent can read issues (`gh auth login`), or give it
   the issue text. Credentials stay out of prompts and Git.
4. Copy the shared prompt and your personal section below into the agent.
   Start with one issue, in the order in [Who starts where](#who-starts-where).
5. For BGL work before #139 lands, use Loghub's public 2,000-line sample:
   `BGL_2k.log`, with `BGL_2k.log_structured.csv` and
   `BGL_2k.log_templates.csv`, from
   [logpai/loghub](https://github.com/logpai/loghub/tree/master/BGL). Keep it
   out of Git like any dataset; small test fixtures cut from it are fine.

## The rule for this sprint: don't wait on a merge

Ten days, with Thanksgiving in the middle, isn't enough for chains of five
people each waiting for the last one's merge. So:

1. **Agree the contract first.** The shapes others build against (the BGL
   format and unit names, `model` on `/api/ask`, the histogram's flagged count)
   are agreed on Friday, and each owner writes theirs into AGENTS.md. After
   that, nobody needs anyone else's code to start.
2. **Build against a mock, a fake or `BGL_2k`**, and switch to the real thing
   when it merges. #99, #109 and #153 are already written this way.
3. **Ship a small first version early.** A thin first PR someone else can use
   is worth more than a complete one on the last day.
4. **Say so at stand-up the moment you're waiting**, with the issue you're
   waiting on. The Scrum Master follows up the same day.

## Starter prompts

As in the earlier kickoffs, paste the shared prompt first, then your personal
section.

### Shared prompt

```text
You are helping me build LogWhisperer, a CSE 115A team project at UC Santa Cruz.
We are in Sprint 4, the last sprint: ship the release by November 29 with BGL
logs working end to end, finish the Sprint 3 carry-over, then our fine-tuned
model. Assignments are in AGENTS.md "Where we are now".

Before writing code:
1. Read AGENTS.md completely, docs/sprint-4-kickoff.md, and my FIRST assigned
   issue and its linked PRs. Check what is already merged.
2. Propose a plan for that issue only: files, tests and any contract it
   depends on. Wait for my OK before writing code.
3. Use agreed contracts exactly. Proposed contracts in the issues and the
   kickoff are not agreed until planning (#137) confirms them.

While working:
- Graded course tasks follow AGENTS.md's course workflow: branch task/<task-id>,
  commit the approved task file alone, push its <task-id>-base tag, then write
  code and tests (test names start with test_US_x_T_y_). Other work uses
  feature/<issue-number>-<short-name>. Never add a task file to an old PR.
- Don't wait on a teammate's merge: build against the agreed contract with a
  mock or fake, or on Loghub's BGL_2k sample, and switch when the real thing
  merges. Say what you mocked in the PR.
- Use dependency injection and fakes so tests need no OpenSearch, model, GPU
  or API key.
- Backend: pytest and ruff check . from backend/. Frontend: npm run lint,
  npm run build and npm test from frontend/. Training: pytest training/tests.
  Until #114 merges, also run python -m pytest eval/tests scripts/tests.
- Keep secrets, .env files, datasets, caches and model files out of Git.
- HDFS must keep working exactly as today; BGL is added next to it.
- Work only on the assigned issues. More scope needs a decision in #137.
- Open a small PR with Closes #<issue>, complete the PR checklist and say what
  you validated and what's still mocked.
- Use the board's Sprint 4, In progress, In review and Done statuses.
```

### Gantamir

Paste the shared prompt, then:

```text
I'm Gantamir (@Gantaaa). My work, in order: #143 flagged count per histogram
bucket, #139 BGL data and demo sample, #115 LLM settings, #114 eval/scripts CI,
#145 score BGL uploads, then #152 serve our model.

Context:
- #143 and #139 block other people, so they come first. Austin's #99 builds
  against #143's response shape: agree that shape with him before coding.
- #139: a contiguous ~100,000-line slice with alert lines; record its SHA-256
  in scripts/README.md like the HDFS sample.
- #145 can start before #141, #142 and #144 merge: write the grouping, storage
  and upload counts against a fake model behind the HDFS scoring interface,
  using the BGL unit naming agreed from #140.
- #152: add "model": "api" | "ours" on POST /api/ask with a fake client; CI
  needs no GPU, model or server. Planning decides whether our model writes
  only the query or the answer too.
```

### Austin

Paste the shared prompt, then:

```text
I'm Austin (@austinlien). My work, in order: #99 timeline chart, #100 drag to
filter, #142 BGL event matching, #153 model toggle, then #155 release.

Context:
- #99: build against a mock of #143's response (agree the shape with Gantamir)
  and switch to the real endpoint when it merges. Andre writes #101's tests
  alongside it.
- #142: start on BGL_2k with its template file; use #141's agreed field
  contract rather than waiting for its merge. #140 decides which templates to use.
- #153: mock the #152 contract (model on /api/ask) until it merges.
- #155: start the demo script and release-notes skeleton early; fill in the
  measured results last.
```

### Andre

Paste the shared prompt, then:

```text
I'm Andre (@Andre-831). My work, in order: #140 BGL spike, #141 BGL parser,
#126 a block's lines in the log table, #109 Explain this block, then #101
timeline tests.

Context:
- #140 and #141 block the rest of Story 8. Work on BGL_2k now; don't wait for
  #139's demo sample.
- #140 (2-hour time box): post the recommended BGL unit grouping and naming in
  #137 by Monday's stand-up at the latest, so #145 and #146 can build on it.
  Code stays in spikes/140-bgl/.
- #141: the upload response gains "format": "hdfs" | "bgl" | "unknown"; HDFS
  parsing must not change.
- #126 and #109 have no blockers (#108's summary endpoint is merged) and are
  good work while waiting on anything.
- #101: write the tests alongside Austin's #99, not after it.
```

### Stanley

Paste the shared prompt, then:

```text
I'm Stanley (@stanleys12), Scrum Master for Sprint 4 (#137 planning, #138
board, stand-ups and burnup). My work, in order: #150 training pairs, #146 BGL
screens, then #154 model comparison.

Context:
- #150 comes first: Stepan's #151 waits on it. Hand-written pairs and the
  checker script need no API key. Push a first verified batch by Monday so
  #151 can do a trial run; the generated pairs follow under the budget cap.
  Every query passes guard_query, every answer is checked by scanning the
  sample, and no evaluation question or prompt example may appear.
- #146: build against mocked BGL responses using #141's agreed format and
  #140's unit naming; HDFS screens must look and behave as today.
- #154: build eval.run's --model option and the comparison table with a fake
  asker now; only the two real runs wait for #152. The API run is also the
  final accuracy run: afterwards run python -m eval.report.
```

### Stepan

Paste the shared prompt, then:

```text
I'm Stepan (@stepm01), Product Owner. My work: #105 accuracy page, #144 BGL
detector, #151 fine-tune.

Context:
- #105 has no blockers; serve eval/results/latest_report.json in the format in
  AGENTS.md.
- #144: set up the training run on BGL_2k with #140's grouping, then rerun on
  #139's split for the recorded F1.
- #151: trial run on #150's first batch, then the full set. Spend nothing
  until the budget cap from #137 is recorded in docs/results.md; record GPU
  hours and dollars there.
- As Product Owner: confirm the contracts in #137 and accept or reject each
  story at the sprint review.
```

## Who starts where

| Person | First work | Next work | Start now without waiting | Proposed reviewers |
|---|---|---|---|---|
| Gantamir | **#143**, **#139** | #115, #114, #145, #152 | #143, #139, #115 and #114 have no dependencies; #145 and #152 against fakes | Stepan #143 (he built #97); Andre #139; Stepan #145; Stanley #152 (#154 uses it) |
| Austin | #99, #100 | #142, #153, #155 | #99 against a mock of #143; #142 on `BGL_2k`; #153 against #152's contract | Stanley #99 and #100 (original frontend); Andre #142; Gantamir #153; Stepan #155 |
| Andre | **#140**, **#141** | #126, #109, #101 | #140 and #141 on `BGL_2k`; #126 and #109 have no blockers | Stepan #140; Austin #141 (#142 uses it); Stanley #126 (built #87's backend); Austin #109 and #101 |
| Stanley | #137, #138, **#150** | #146, #154 | #150's hand-written pairs and checker; #146 and #154 against mocks and fakes | Stepan #150 (#151 uses it); Andre #146; Gantamir #154 |
| Stepan | #105 | #144, #151 | #105 has no blockers; #144 and #151 trial runs on `BGL_2k` and #150's first batch | Stanley #105 (US-6-T-3's format) and #151; Gantamir #144 (#145 uses it) |

**Bold** issues block someone else, so they come first. Reviewers are
proposals; a PR still needs a teammate's real approval and passing CI.

## Capacity

Estimates from the issues, in ideal hours:

| Person | Assigned work | Hours |
|---|---|---|
| Gantamir | #143 3, #139 2, #115 1, #114 1, #145 3, #152 4 | 14 |
| Austin | #99 5, #100 3, #142 3, #153 2, #155 2 | 15 |
| Andre | #140 2 (time box), #141 3, #126 3, #109 4, #101 3 | 15 |
| Stanley | #150 4, #146 2, #154 2, plus Scrum 3 | 11 |
| Stepan | #105 4, #144 4, #151 5, plus Product Owner 3 | 16 |
| **Total** | | **71** |

Using the Sprint 2 rule of about 10 hours per person per week with a 15%
reserve, 10 days with Thanksgiving gives roughly **60 hours**. The plan is
already a little over, before Story 9 (#147–#149, 9 hours, no owner). That's
why Story 10 stays first to cut, and why Story 9 needs a decision on Friday.
Every person has at least two graded course tasks in their list.

## The three chains and how they're broken

**BGL (Story 8):** #139 data → #140 spike → #141 parser → #142 events → #144
model → #145 scoring → #146 screens.

- #140, #141, #142 and #144 start on `BGL_2k` at the same time, not one after
  another. #139's demo sample is for the final runs and the demo.
- #140 posts its unit naming **by Monday's stand-up**, so #145 and #146 can
  build against it.
- #145 and #146 build against fakes and switch to the real model and parser
  when they merge.

**Our model (Story 10):** #150 pairs → #151 fine-tune → #152 backend → #153
toggle and #154 comparison.

- #150 ships a first verified batch early; #151 starts on it and retrains when
  the full set lands.
- #152, #153 and #154 build against the contract with fakes. Only #154's two
  real runs need the trained model.
- #151 spends nothing until the budget cap is agreed.

**Timeline (Story 5):** #143 flagged count → #99 chart → #100 drag → #101
tests. #99 uses a mock of #143's response; #101's tests are written with #99.

## Decisions for planning (Friday, Nov 20)

| # | Decision | Proposed |
|---|---|---|
| 1 | Points for Stories #8, #9 and #10 (planning poker); remove `draft-estimate` | The drafts: 8, 5, 8 |
| 2 | Story #9 (#147–#149) has no owner | Cut it now unless someone with room takes #147 (no dependencies); keep §1's order otherwise |
| 3 | BGL line format and the upload's `format` field (#141) | As proposed in #141 |
| 4 | How a BGL unit is grouped and named in `anomalies` (#140) | #140's recommendation, by Monday |
| 5 | #143's flagged-count response shape (#99 builds on it) | Gantamir and Austin agree it Friday |
| 6 | `model` on `/api/ask`; our model writes only the query, or the answer too (#152) | Query only, so #154 compares like with like |
| 7 | `group_by` on the histogram (#147) | Only if Story #9 stays |
| 8 | Fine-tuning budget cap, recorded in `docs/results.md` | A dollar figure covering #151's GPU time and #150's API calls |
| 9 | Sprint review, retrospective and release dates | Review and retrospective Sat Nov 28; release tagged by Sun Nov 29 |
| 10 | Fri Nov 27 stand-up (day after Thanksgiving) | Written in Slack instead of a call |

Each contract's owner adds it to AGENTS.md in their PR once it's agreed.

## Checkpoints (proposed)

| By | What should be merged or posted |
|---|---|
| Mon Nov 23 | #143, #139 and #115 merged; #140's findings posted; #150's first batch pushed; contracts 3–6 written down |
| Wed Nov 25 | #141, #99 and #126 merged; #142 and #144 have first results; #151 trial run done |
| Fri Nov 27 | #142, #144, #145 and #151 merged; every feature PR open |
| Sat Nov 28 | Everything merged; full flow checked on `main` with Docker Compose; sprint review and retrospective |
| Sun Nov 29 | #154's final runs recorded; release tagged (#155) |

If a checkpoint slips, the Scrum Master raises it at the next stand-up and the
Product Owner decides what to cut, in the order above.

## Scope

In scope: the issues in [Who starts where](#who-starts-where). #111 and #112
have no owner and are outside Sprint 4. Story #9 waits for decision 2. Keep
parent stories open until every acceptance criterion passes; a story's tasks
merging isn't enough on its own.

## Validation and handoff

Backend changes run `pytest` and `ruff check .` from `backend/`. Frontend
changes run `npm run lint`, `npm run build` and `npm test` from `frontend/`.
Training changes run `pytest training/tests` and
`ruff check --config backend/pyproject.toml training` from the repository
root. Until #114 merges, also run:

```bash
python -m pytest eval/tests scripts/tests
ruff check --config backend/pyproject.toml eval scripts
```

Move a card to In progress when work starts and In review when its PR is ready
for review; keep draft PRs In progress. Mention blockers at stand-up. Review,
passing CI and the issue's acceptance criteria still apply before merging.
