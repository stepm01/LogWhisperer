# Sprint 3 kickoff: starter prompts and handoffs

Finish anomaly detection and question answering, then add the timeline. The
confirmed allocation, effort estimates and deferred scope live in
[planning issue #116](https://github.com/stepm01/LogWhisperer/issues/116).
Austin is Scrum Master and Stepan is Product Owner. Dates remain unset.

Read [AGENTS.md](../AGENTS.md) and your assigned issue before editing code.
Use one issue per branch from current `main`, propose the files and validation
for that issue, and get the human's OK before writing code. Keep existing
partially implemented tasks with their owners.

Start with the [agent prompts](#starter-prompts), then check the
[handoff table](#who-starts-where) and
[pending contracts](#contracts-to-agree-before-dependent-implementation).
Austin's ongoing Scrum work is tracked in
[#123](https://github.com/stepm01/LogWhisperer/issues/123); the
[Scrum notes and burnup guide](sprint-3-scrum.md) covers stand-ups and sprint review.
The [earlier-sprint materials audit](sprint-3-preparation.md) explains which
existing resources carry forward and which Sprint 3 equivalents were added.

## Before you start

1. Update a clean checkout of `main` without discarding existing work. PR #122
   contains this guide until it is reviewed and merged.
2. Read AGENTS.md, #116 and your assigned issue, plus its existing PR if there
   is one. Check current GitHub state before repeating any carried-over work.
3. Make sure your coding agent can read issues (`gh auth login`), or give it
   the issue text. Credentials stay outside prompts and Git.
4. Copy the shared prompt and your personal section below into the agent.
   Start with one issue, keeping the dependency order in #116.
5. Use the existing setup in [README.md](../README.md),
   [scripts/README.md](../scripts/README.md), [eval/README.md](../eval/README.md)
   and [training/README.md](../training/README.md). Anomaly and QA acceptance
   use the whole-block `hdfs_demo.log`; the first-100k sample remains useful
   for the upload speed check. #117's model bootstrap fixes are merged; follow
   the model export setup in README.md. #115's LLM environment wiring and the
   complete ask flow remain prerequisites for live question answering.

## Starter prompts

As in the Sprint 1 and Sprint 2 kickoffs, paste the shared prompt first, then
your personal section. The sections below reflect the confirmed allocation;
the earlier kickoff assignments are historical.

### Shared prompt

```text
You are helping me build LogWhisperer, a CSE 115A team project at UC Santa Cruz.
We are in Sprint 3: finish anomaly detection and question answering, then add
the timeline. Use the confirmed allocation in issue #116.

Before writing code:
1. Read AGENTS.md completely, docs/sprint-3-kickoff.md, and my FIRST assigned
   issue and its linked PRs. Check what is already merged, implemented or reviewed.
2. Propose a plan for that issue only: files, validation and any missing contract
   or owner agreement. Wait for my OK before writing code.
3. Use approved contracts exactly. Pending examples in the kickoff are proposals;
   get owner agreement before freezing shared mocks or implementing new contracts.

While working:
- One issue per branch from current main. Course tasks follow AGENTS.md's course
  workflow: task/<task-id>, commit the approved task file alone, then push its
  immutable base tag before implementation or tests. Other work uses
  feature/<issue-number>-<short-name>. Never retrofit a task file into an old PR.
- Keep work in the assigned areas and coordinate shared files with their owners.
- Use dependency injection and fakes so tests need no OpenSearch, model or API key.
- Run pytest and ruff check . from backend/ for backend changes; npm run lint and
  npm run build from frontend/ for frontend changes, plus npm test after #125
  merges. Merge #125 before dependent frontend course tasks. Run the relevant training,
  evaluation and script checks documented in the kickoff when those areas change.
- Keep secrets, .env files, datasets, caches and model artifacts out of Git.
- Preserve the agreed exact-zero count behavior in #68: answered with zero,
  without evidence citations. Keep #103 pending for the PO's clarification.
- Work only on the accepted allocation. Additional scope needs a capacity decision.
- Open a small PR with Closes #<issue>, complete the PR checklist and summarize
  changes, validation and remaining dependencies. Ongoing planning/process issues
  stay open until their own completion criteria are satisfied.
- Use the board's Sprint 3, In progress, In review and Done statuses as in AGENTS.md.
```

### Austin

Paste the shared prompt, then:

```text
I'm Austin (@austinlien), Scrum Master for Sprint 3.
My #63 / PR #121 and #68 / PR #118 handoffs are merged. My new work is #125
frontend test runner (2 h), then #99 timeline chart and #100 drag-to-filter.
#116 and #123 are ongoing coordination. #99 / US-5-T-3 is a Sprint 3 submission.

Context:
- #125 is accepted Sprint 3 infrastructure assigned to me, not a graded course
  task. Use feature/125-frontend-tests and a separate PR without US task tags.
  Draft PR #134 contains the runner; coordinate package/configuration changes
  with Andre's draft PR #130.
  Merge the runner before #99 implementation; #99 then gets its own spec-first
  task branch and immutable tags. Keep its draft outside Git until ready.
- #99 depends on the histogram shape from Stepan's #97 and Gantamir's #98.
  After those owners agree it, use an exact fixture while the endpoints are built.
- Show total, WARN and ERROR series and labelled anomaly markers. Follow #99's
  SVG-first guidance, accessibility, light/dark and phone-width requirements.
- #100 writes the existing inclusive start/end log filters; agree how bucket-end
  selection avoids including the following bucket. Preserve the other URL filters.
- Coordinate frontend/src/api.ts, LogsPage and chart edits with Andre/Gantamir;
  Stanley is the proposed reviewer for my timeline UI.
- For Scrum, use docs/sprint-3-scrum.md: maintain the board, record actual stand-up
  observations and scope changes, and keep dates unset until the team confirms them.
```

### Gantamir

Paste the shared prompt, then:

```text
I'm Gantamir (@Gantaaa). #62 / PR #117 is merged. My Sprint 3 order is #69 ask endpoint,
#115 LLM settings, #113 real anomaly UI, #98 anomaly timestamps, and #114 eval/scripts CI.

Context:
- #117's model path and bootstrap fixes are merged. Follow the README's model
  export/setup steps; do not repeat the implementation.
- #69 adapts #68's AnswerResult; agree the HTTP fields, errors and token usage
  with Austin, Andre and Stanley before freezing the shared mock.
- #115 passes the LLM settings through Compose from untracked .env values.
  Count any overlap with #69 once; real QA/evaluation needs this configuration.
- #113 integrates #62/#63's real anomaly results with explicit loading/error/empty
  behavior. Andre is the proposed reviewer for frontend and ask integration.
- #98 extends #97's histogram and the anomaly mapping/API. Agree timestamp
  nullability, old-document behavior, bucket boundaries and filters with Stepan
  and Austin; a fake anomaly reader allows independent work before #62 merges.
- #114 adds the existing eval/tests and scripts/tests suites to CI without live
  services, datasets or credentials. Reuse the repository's existing CI conventions.
- #125 adds frontend test infrastructure separately under Austin; #114 remains mine.
- Coordinate shared upload code, router registration and frontend client types.
```

### Stanley

Paste the shared prompt, then:

```text
I'm Stanley (@stanleys12), coordinating Story #3. #61 / PR #96, #87 / PR #119 and
#104 / PR #132 are merged. My remaining work is #65 anomaly tests and #70's first
evaluation; follow the report's merged format for integration.

Context:
- #96 and #119 are merged. Reuse both split results and the backend block filter;
  do not repeat those implementations.
- #65 uses fake scoring/retrieval and checks the stored flagged verdict, grouping,
  storage, stable ordering, pagination and Story #3's backend acceptance criteria.
  Finish live integration after #62 and #63 are merged.
- Stepan coordinates the existing PR #91 scorer fixes; coordinate that handoff
  rather than duplicating it. #70's live run needs #69 and #115. Record real
  accuracy, timing and cost evidence; the team/PO must confirm the accuracy target.
- #104's report is merged. Reuse its saved-input JSON and run/split/model metadata
  when integrating #70; the live ask flow is still required for final results.
- Report the configured app model separately from evaluated candidates. Preserve
  the documented result that the LSTM does not beat the lookup rule on these splits.
- Coordinate docs/results.md edits with the other current experiment/report owners.
```

### Andre

Paste the shared prompt, then:

```text
I'm Andre (@Andre-831). My Sprint 3 work is #71 ask UI and #72 ask tests, the
#87 frontend / PR #120 handoff, and #101 timeline tests and speed checks.

Context:
- #120 and #119 are merged and #87 is closed as completed. Reuse their filters.
- Austin owns #125, the Sprint 3 runner prerequisite. Draft PR #130 does not
  replace it; merge #125 before dependent frontend course implementation/tests.
  Coordinate shared package/config changes and follow the spec-first workflow.
- #71 and #72 use the agreed #69 response. Build against an exact typed mock
  and fake LLM/search dependencies while Gantamir implements the HTTP adapter.
- Cover answered, no_match and unsupported states, real line citations and
  unavailable-model errors. An exact count of zero is answered, not no_match.
- #101 depends on #97/#98's agreed histogram behavior. Prepare offline coverage,
  then verify the real demo counts and the issue's speed check after integration.
- Coordinate frontend/src/api.ts and LogsPage with Austin's timeline work and
  Gantamir's #113 integration; use separate issue branches and small PRs.
- My Sprint 2 Scrum Master role has passed to Austin for Sprint 3.
```

### Stepan

Paste the shared prompt, then:

```text
I'm Stepan (@stepm01), Product Owner. My Sprint 3 work is coordinating PR #91's
scoring fixes, #97 histogram backend, and #102 verified questions 31-65. I also
clarify #103; it remains pending and unassigned until scope/capacity is confirmed.

Context:
- PR #91's malformed-time fixes passed re-review. Changes are still requested
  for yes/no scoring when a clause mixes positive and negated log-level counts.
  Coordinate with Stanley and preserve the existing runner/regression coverage.
- #97 reuses log query/time-filter behavior and exposes the histogram through
  injected retrieval. Agree bucket/range limits and the #98 flagged-count behavior
  with Gantamir, Austin and Andre before freezing the frontend fixture.
- #102 verifies questions against source data and records how_verified; it can
  start independently of the live LLM endpoint. Reuse the fixed demo sample and
  verifier. Reserve IDs 66-100 for the pending #103 work.
- Clarify suitable unsupported/no-match examples in #103 while preserving #68's
  agreed answered-zero behavior. Additional question work needs an owner/capacity
  decision before implementation.
- #118 is merged; reuse its answer contract. PR #127 has new commits and its
  merge conflict is resolved; the existing change requests still need re-review.
- Keep scope and acceptance decisions in #116 and the owning issues, then update
  agreed contracts in AGENTS.md in their implementation PRs.
```

## Who starts where

| Person | First work | Next work | Review handoff from #116 |
|---|---|---|---|
| Austin | #125 frontend test runner, assigned and in progress; #63/#68 merged | Merge #125 before #99 timeline (Sprint 3), then #100 range selection; #116 and Scrum ongoing | Stanley reviews timeline UI; teammate review required for #125 |
| Gantamir | #62 / PR #117 merged; #69 / PR #133; #115 before live questions | #113 real anomaly UI, #98 timestamps and flagged buckets, #114 evaluation/scripts CI | Andre reviews frontend and ask integration |
| Stanley | #61/#87/#104 merged; #65 anomaly tests; #70 / PR #131 | Integrate actual saved QA/detector results through the merged report | Austin reviews search work; Stepan can review model work |
| Andre | #71 / draft PR #130; #72 ask tests against the agreed ask contract; runner #125 must merge first | #87 merged; #101 timeline tests and speed check | Coordinate frontend changes with Stanley and other current editors |
| Stepan | Coordinate PR #91 scorer fixes | #97 histogram API; #102 verified questions 31–65; clarify #103 | Gantamir reviews the histogram contract |

Reviewers above are proposed handoffs, not evidence that a person has accepted
a review or approved a contract. A PR still needs a teammate's actual approval
and passing CI before merge.

## Integration status checked November 18, 2026

This is a dated snapshot. Check GitHub before starting or treating a dependency
as available on `main`.

| Work | Status | What still enables the next task |
|---|---|---|
| #61 / PR #96, DeepLog training | Merged with both HDFS split results | This does not select the app's scoring model |
| #87 backend / PR #119 | Merged | Repeated `block_id` filtering is available on `main` |
| #87 frontend / PR #120 | Merged; #87 closed as completed | Reuse alongside #119 |
| #62 / PR #117, upload scoring | Merged | Follow the documented model export/bootstrap before live upload scoring |
| #63 / PR #121, anomaly retrieval | Merged | Live scored data still needs #62 |
| #68 / PR #118, answer generation | Merged | #69 / PR #133 integrates the HTTP adapter; still open |
| #70 / PR #91, evaluation runner | Changes still requested after re-review; malformed timestamps fixed | Fix mixed positive/negated count scoring; PR #131 is also open, not reviewed by this snapshot |
| #114 and #115, CI and LLM configuration | Assigned to Gantamir; open | CI must include evaluation/scripts tests; Compose must pass the LLM settings for live questions |
| #97 / PR #127, histogram | Changes requested; new head d172661; merge conflict resolved | Re-review the requested incomplete-result and level-count fixes; agree #98 rollout |
| #125 / draft PR #134, frontend runner | Accepted into Sprint 3; Austin assigned; 2 component tests, lint and build pass locally | Teammate review and merge before #99 and other dependent frontend course tasks |
| #122, Sprint 3 documentation | Ready for review, open | Teammate review and merge publish this guide on `main` |
| #71 / PR #130 | Draft ask UI | Not reviewed by this snapshot; runner and agreed ask contract remain prerequisites |
| #104 / PR #132 | Merged report implementation | Reuse the merged report interface and validate actual run inputs |

This refreshed observation supersedes the earlier kickoff status. PRs #117 and
#132 merged during this update; PR #91 still has a scoring finding. New PRs are listed for
orientation, without claiming approval or contract agreement.

#125 adds 2 ideal hours to the accepted allocation: new-work estimates rise from
31 h to 33 h. The original 61–68 h overall baseline becomes 63–70 h before
re-estimating delivered handoffs. These are planning estimates, not measured or
current remaining hours. No other assignment changes. Burnup scope is now 21
implementation issues, with #61/#62/#63/#68/#87/#104 closed as completed at the
latest check. The CSV preserves the earlier four-completed observation as well.

## Contracts to agree before dependent implementation

The examples below are copied from issue proposals. They are not new approved
API contracts. Record owner agreement in the linked issue and add the final
contract to AGENTS.md in the implementation PR. A reviewed fixture can then
let frontend and backend work independently.

### Timeline: #97, #98, #99, #100 and #101

Stepan owns #97, Gantamir owns #98, Austin owns #99/#100 and Andre owns #101.
The proposed #97 request is:

```text
GET /api/logs/histogram?file_id=&interval=&q=&level=&start=&end=
```

The proposed response, including #98's additional `flagged` field, is:

```json
{
  "interval": "15m",
  "buckets": [
    {
      "start": "2008-11-09T20:30:00",
      "total": 812,
      "levels": {"INFO": 790, "WARN": 22},
      "flagged": 3
    }
  ]
}
```

The issue proposals specify UTC buckets in time order, empty buckets inside the
range, no timestamp-less lines, and `buckets: []` for an unknown file. Supported
intervals are `1m`, `5m`, `15m`, `1h`, `6h`, `1d`; #97 selects one automatically
unless overridden. #98 counts flagged blocks by their first timestamp and adds
`first_timestamp` and `last_timestamp` to anomaly documents and API items.

Resolve these details together before freezing the mock:

- How the automatic interval and filled bucket range are chosen when bounds
  are omitted, and how large ranges or explicit small intervals are bounded.
- Whether the latest `block_id` filter also applies to the histogram and how
  text/level/time filters affect the flagged-block counts.
- How a block with no usable timestamps and older anomaly documents represent
  the two new timestamp fields; whether re-uploading is required.
- Whether `flagged` is absent before #98 or always present after integration,
  and whether a level absent from a bucket is omitted or explicitly zero.
- How dragging maps a bucket's end to the existing inclusive `start`/`end`
  filters without including the following bucket.

After agreement and #125's merge, Austin can implement #99 against that exact fixture while
Stepan builds #97 and Gantamir uses a fake anomaly reader for #98. Andre can
prepare #101 assertions against the agreed counts and intervals.

### Questions: #68, #69, #70, #71, #72 and #115

Gantamir owns #69, Andre owns #71/#72, Austin owns #68, and Stanley owns #70.
The #69 proposal is `POST /api/ask` with `file_id` and `question` in the body.
Its response lists `status` (`answered`, `no_match`, `unsupported`), `answer`,
`query`, at most 20 `LogLine` evidence items in `lines`, `model` and `took_ms`.
It proposes these errors:

```text
400 {"detail": "Question is empty."}
502 {"detail": "The language model is unavailable."}
```

Use PR #118's implemented `AnswerResult` when agreeing the HTTP adapter. Its
existing approved behavior treats an exact zero count as `answered`, with
`There are 0 matching log lines.` and no citations. Other empty results return
`no_match` with `I don't know.` Unsupported queries preserve their explanation.
Do not reinterpret exact zero as `no_match` while wiring the endpoint.

Resolve these details before Andre freezes the UI mock and backend assertions:

- Field types and nullability for each status, especially `query` when unsupported.
- File-ID validation, unknown-file handling, and search/incomplete-result errors.
- Token usage representation for #70's cost calculation: PR #91 expects
  `usage.input_tokens` and `usage.output_tokens`; PR #118 supplies token totals
  internally. The proposed HTTP response does not yet include usage.
- Which work in #69 covers #115, so environment setup is counted once.

The query and answer code, HTTP endpoint and tests must use fake dependencies
in CI. Andre can build #71/#72 against an agreed fixture while #69 is pending;
live integration and the first evaluation run need #68/#69 and #115. The LLM
key belongs in an untracked `.env`, never in an issue, fixture or PR.

### Combined report: #104 (merged handoff)

Stanley's #104 implementation merged in PR #132. Read [eval/README.md](../eval/README.md)
and `eval/report.py` for the saved-input/output contract of `python -m eval.report`;
reuse its fixtures before connecting future consumers. It makes no API calls.
Validate saved inputs and model/split/run metadata rather than inventing results
or a second incompatible report format. The report must
distinguish an evaluated model from the model actually configured in the app:
merging #96 alone does not select the LSTM for production. Final accuracy work
still depends on the question sets and live ask flow.

## Scope and file ownership

The assignments in #116 authorize the documented area rotations. Coordinate
shared `frontend/src/api.ts`, `LogsPage`, router registration and
`docs/results.md` changes before editing them. Keep #87's backend and frontend
PRs separate; only its final integrating PR closes the issue.

#103 remains pending and unassigned for Stepan's clarification. Its current
zero-error example conflicts with the exact-zero behavior already agreed for
#68. Preserve that behavior and resolve the evaluation examples before signup.

#105, #106, #107–#111 and #112 remain outside the confirmed allocation. Confirm
capacity before pulling them; confirm model quality before any model switch.
Story 6 remains open until its required question coverage, reporting, accuracy
run and other acceptance criteria pass. Parent stories are not completed by
finishing only the assigned subset.

## Validation and handoff

Backend changes run `pytest` and `ruff check .` from `backend/`. Frontend changes
run `npm run lint` and `npm run build` from `frontend/`, plus `npm test` after
#125 merges. The runner must merge before dependent frontend course work. Training changes run
`pytest training/tests` and `ruff check --config backend/pyproject.toml training`
from the repository root using the training environment. Until #114 merges,
run the evaluation and script suites explicitly as well:

```bash
python -m pytest eval/tests scripts/tests
ruff check --config backend/pyproject.toml eval scripts
```

Use synthetic data and fake search/model dependencies for tests; no running
OpenSearch, dataset or API key should be required in CI. Integration work also
needs the real demo sample and the normal end-to-end checks in its issue.

Move a card to In progress when work starts and In review when a PR is ready
for teammate review. Keep draft PRs In progress. Mention blockers at stand-up,
re-estimate remaining work as needed, and reduce the next queue if capacity
changes. Review, passing CI and the issue's acceptance criteria still apply.
