# Release rehearsal and publication checklist

Tracking #155. Prepared November 21, 2026; the fresh-clone record and the
checks below were filled in on November 29 from the [test report](test-report.md). Austin owns the release preparation.
A teammate other than Austin must perform the fresh-clone check, and the
Product Owner must accept the release before a v1.0 tag is published.

## Independent fresh-clone record

| Field | Record |
|---|---|
| Checker (other than Austin) | Stepan (@stepm01), November 29, 2026 |
| Date and operating system | November 29, 2026; macOS with Docker Desktop |
| Exact main commit tested | `d0e9cb7` (new `git clone`) |
| README-only setup result | **Not complete.** The app ran from a fresh source checkout with prerequisites already prepared: `.env` from `.env.example`, `docker compose up -d`, health ok. The images weren't rebuilt (Docker Hub pulls timed out) and the model files were copied from an existing export ([test report §3](test-report.md#3-fresh-clone-check-docker-compose-readme-only)). To close the gate, rerun the documented build and model export on the final candidate |
| Required README corrections | Added: how to refresh the `frontend-node-modules` volume after dependency changes |
| Sample hashes and configured model names | `hdfs_demo.log` `f214240d…`; `lookup-rule-hdfs-v1`, `lookup-rule-bgl-v2`, `claude-haiku-5-5` |
| Upload/browse/filter/anomaly/timeline/question results | Pass: 24 of 24 end-to-end checks ([test report §2](test-report.md#2-end-to-end-checks-on-real-data)) |
| BGL and timeline-option checks, if accepted scope includes them | BGL pass (3,091 of 7,047 nodes flagged). Timeline options (#186) pass on `86f8e2a` (scenario 12) |
| Evidence, failures and linked fixes | [test-report.md](test-report.md); stale frontend volume (README fix); BGL end-of-minute filter (known problem) |

## Preparation and verification

- [x] Confirm the final accepted scope and cut order with the PO (#137).
- [x] Merge only reviewed PRs with passing CI, using merge commits.
- [ ] Verify course task base/done tags; never rewrite a tagged spec commit.
- [x] Prepare the HDFS anomaly artifact and fixed whole-block demo sample as
  documented; do not commit datasets, models or ignored environment files.
- [x] Verify the exact questions/expected answers in [demo.md](demo.md) against
  the checksum-pinned sample with eval.verify, independently of the LLM.
- [x] Resolve the #115 Compose/environment handoff for live API questions.
- [ ] Have the independent checker follow the README alone from a clean clone.
  Record missing prerequisites or configuration as failures and fix the README
  through a reviewed PR. Existing-machine success is not a fresh-clone result.
- [x] Exercise the full HDFS flow on the final main commit, including actual
  stored anomaly markers, query/citation behavior and selected time bounds.
- [x] If BGL is included, verify #139's label-free demo sample/hash and all
  parser/matcher/detector/UI handoffs. Record matching coverage and detector
  quality separately. Do not use BGL_2k as the final detector-quality result.
- [ ] Check the BGL subsecond range boundary described below.
- [x] If #186 is included, exercise the bucket-size and line/bar controls
  with the BGL screens. Record Story 9 as partial unless #195, #186 and #149
  are all merged and accepted.
- [ ] Story 10 was accepted on November 30 (#10). On the final candidate, ask
  one question with **Our fine-tuned model** while
  `training/serve_query_model.py` runs, and one with the API model.
- [ ] Replace README placeholders and reconcile its scope/results/setup with
  accepted merged evidence; use the 65-question target from #137 where relevant.
- [ ] Rehearse [demo.md](demo.md), then fill its rehearsal record.
- [x] Finalize [release-notes.md](release-notes.md), retaining actual limitations.

## Open checks found during preparation

### LLM configuration in Docker Compose (#115)

Resolved by #190 (merged November 29): Compose passes `ANTHROPIC_API_KEY` and
`LLM_MODEL` from `.env` to the backend. Checked in the fresh-clone run: the key
reaches the container and Ask answers live.

### BGL end-of-minute filtering (#100 / #146 handoff)

The current frontend toLogsQuery maps end=2005-06-03T15:42 to the inclusive
API bound 2005-06-03T15:42:59. A valid BGL line at
2005-06-03T15:42:59.675872 lies after that bound, although it belongs to the
selected minute. Reproduce with a tiny BGL fixture and that From/To range;
confirm the table, histogram and drag selection include the entire intended
minute after the owners agree and implement a correction. This preparation PR
records the gap and does not change time-filter contracts or runtime code.

## Publication gate

- [ ] Every claimed story meets its acceptance criteria and is accepted by PO.
- [ ] A teammate has completed the final README-only fresh-clone check.
- [x] The final-main runtime flow, tests and required reports pass.
- [ ] The demo, README and release notes are merged through reviewed PRs.
- [ ] Record PO acceptance, the accepted commit and the actual release date.
- [ ] At the end of Sprint 4 (Tuesday, December 1), create release/v1.0 from the accepted main
  commit. Tag that same commit v1.0 and publish the GitHub release with the
  final notes.
- [ ] Record the release URL and completed course-task submissions separately.
