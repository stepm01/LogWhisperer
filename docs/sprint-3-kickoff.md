# Sprint 3 kickoff and handoffs

Finish anomaly detection and question answering, then add the timeline. The
confirmed allocation, effort estimates and deferred scope live in
[planning issue #116](https://github.com/stepm01/LogWhisperer/issues/116).
Austin is Scrum Master and Stepan is Product Owner. Dates remain unset.

Read [AGENTS.md](../AGENTS.md) and your assigned issue before editing code.
Use one issue per branch from current `main`, propose the files and validation
for that issue, and get the human's OK before writing code. Keep existing
partially implemented tasks with their owners.

## Who starts where

| Person | First work | Next work | Review handoff from #116 |
|---|---|---|---|
| Austin | Complete #63 / PR #121 and #68 / PR #118 reviews | #99 timeline, then #100 range selection; #116 and Scrum ongoing | Stanley reviews timeline UI; Stepan's review is requested on #118 |
| Gantamir | Fix #62 / PR #117; implement #69; prepare #115 before live questions | #113 real anomaly UI, #98 timestamps and flagged buckets, #114 evaluation/scripts CI | Andre reviews frontend and ask integration |
| Stanley | Complete #61 / PR #96 handoff; #65 anomaly tests; #70 first evaluation | #87 backend is merged in PR #119; #104 combined report follows capacity and format agreement | Austin reviews search work; Stepan can review model work |
| Andre | #71 ask UI and #72 ask tests against the agreed ask contract | Complete #87 frontend / PR #120 handoff; #101 timeline tests and speed check | Coordinate frontend changes with Stanley and other current editors |
| Stepan | Coordinate PR #91 scorer fixes | #97 histogram API; #102 verified questions 31–65; clarify #103 | Gantamir reviews the histogram contract |

Reviewers above are proposed handoffs, not evidence that a person has accepted
a review or approved a contract. A PR still needs a teammate's actual approval
and passing CI before merge.

## Integration status checked November 18, 2026

This is a dated snapshot. Check GitHub before starting or treating a dependency
as available on `main`.

| Work | Status | What still enables the next task |
|---|---|---|
| #61 / PR #96, DeepLog training | Approved; both HDFS splits and results included; not yet merged | Merge after normal checks. This does not select the app's scoring model |
| #87 backend / PR #119 | Merged | Repeated `block_id` filtering is available on `main` |
| #87 frontend / PR #120 | Approved; not yet merged | Merge and check together with #119 before closing #87 |
| #62 / PR #117, upload scoring | Changes requested | Resolve default model path and document complete model bootstrap |
| #63 / PR #121, anomaly retrieval | Published as a draft; 356 backend tests and Ruff pass locally; not yet on `main` | Complete review and merge independently of scoring; live scored data needs #62 |
| #68 / PR #118, answer generation | Ready for review; Stepan's review requested; passing CI | Teammate approval and merge before #69 integrates it |
| #70 / PR #91, evaluation runner | Changes requested | Fix yes/no scoring and malformed timestamp handling; first live accuracy run also needs #69 and #115 |
| #114 and #115, CI and LLM configuration | Assigned to Gantamir; open | CI must include evaluation/scripts tests; Compose must pass the LLM settings for live questions |

The old PR #96 merge conflict and missing hdfs_v2 follow-up are resolved. Avoid
repeating that work. PRs #91 and #117 have no fix commits since the existing
change requests as of this snapshot.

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

After agreement, Austin can implement #99 against that exact fixture while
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

### Combined report: #104

Stanley owns #104. Agree the JSON input and output fixtures before connecting
the report to future consumers. The issue proposes a command `python -m
eval.report`, reading existing evaluation results and detector scores and
writing `eval/results/latest_report.json` without making API calls.

Decide how the report identifies the evaluated model, dataset split, source run,
metrics, timestamp, and missing results. Check PR #91's saved run format and PR
#96's `model.json` before adding a second incompatible format. The report must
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
run `npm run lint` and `npm run build` from `frontend/`. Training changes run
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
