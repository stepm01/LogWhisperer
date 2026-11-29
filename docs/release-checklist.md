# Release rehearsal and publication checklist (draft)

Tracking #155. This checklist is prepared November 21, 2026; it does not mark
any runtime or release check complete. Austin owns the release preparation.
A teammate other than Austin must perform the fresh-clone check, and the
Product Owner must accept the release before a v1.0 tag is published.

## Independent fresh-clone record

| Field | Record |
|---|---|
| Checker (other than Austin) | pending |
| Date and operating system | pending |
| Exact main commit tested | pending |
| README-only setup result | not run |
| Required README corrections | pending |
| Sample hashes and configured model names | pending |
| Upload/browse/filter/anomaly/timeline/question results | not run |
| BGL and timeline-option checks, if accepted scope includes them | not run |
| Evidence, failures and linked fixes | pending |

## Preparation and verification

- [ ] Confirm the final accepted scope and cut order with the PO (#137).
- [ ] Merge only reviewed PRs with passing CI, using merge commits.
- [ ] Verify course task base/done tags; never rewrite a tagged spec commit.
- [ ] Prepare the HDFS anomaly artifact and fixed whole-block demo sample as
  documented; do not commit datasets, models or ignored environment files.
- [ ] Verify the exact questions/expected answers in [demo.md](demo.md) against
  the checksum-pinned sample with eval.verify, independently of the LLM.
- [ ] Resolve the #115 Compose/environment handoff for live API questions.
- [ ] Have the independent checker follow the README alone from a clean clone.
  Record missing prerequisites or configuration as failures and fix the README
  through a reviewed PR. Existing-machine success is not a fresh-clone result.
- [ ] Exercise the full HDFS flow on the final main commit, including actual
  stored anomaly markers, query/citation behavior and selected time bounds.
- [ ] If BGL is included, verify #139's label-free demo sample/hash and all
  parser/matcher/detector/UI handoffs. Record matching coverage and detector
  quality separately. Do not use BGL_2k as the final detector-quality result.
- [ ] Check the BGL subsecond range boundary described below.
- [ ] If #186 is included, exercise the bucket-size and line/bar controls
  with the BGL screens. Record Story 9 as partial and app integration of the
  trained model as backlog.
- [ ] Replace README placeholders and reconcile its scope/results/setup with
  accepted merged evidence; use the 65-question target from #137 where relevant.
- [ ] Rehearse [demo.md](demo.md), then fill its rehearsal record.
- [ ] Finalize [release-notes.md](release-notes.md), retaining actual limitations.

## Open checks found during preparation

### LLM configuration in Docker Compose (#115)

Current docker-compose.yml forwards only OPENSEARCH_URL and MODEL_PATH to the
backend. The app's get_llm_client reads its key from the process environment;
there is no checked-in .env loader or backend env_file entry. A root .env file
by itself therefore does not demonstrate that the backend receives the key.
The configuration owner must complete and document this handoff before live
Q&A and README-only Docker setup can be signed off. Never print a secret as proof.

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
- [ ] The final-main runtime flow, tests and required reports pass.
- [ ] The demo, README and release notes are merged through reviewed PRs.
- [ ] Record PO acceptance, the accepted commit and the actual release date.
- [ ] On Sunday, November 29, create release/v1.0 from the accepted main
  commit. Tag that same commit v1.0 and publish the GitHub release with the
  final notes.
- [ ] Record the release URL and completed course-task submissions separately.
