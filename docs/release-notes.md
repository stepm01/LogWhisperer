# v1.0 release notes (draft)

Prepared November 21, 2026 for #155 against preparation baseline
f1e66d8. The release is planned for November 29, 2026. **No release tag or
Product Owner acceptance is recorded by this document.** Update it from the
final main commit and accepted results before publishing.

## Candidate features

The current merged baseline supports HDFS uploads, raw/parsed log browsing,
text/level/time/block filters, stored block anomaly scores, cited question
answers, a log-activity timeline and cached checked block-summary endpoints.
It also detects/parses BGL fields and returns histogram flagged-block counts.
These describe implemented pieces; final story acceptance and end-to-end
rehearsal are recorded separately in the release checklist.

The following remain pending in this preparation snapshot:

| Feature | Handoff before claiming it shipped |
|---|---|
| Drag-to-filter | #166 review/merge and final-main integration |
| BGL event matching | #175 review/merge and #139 demo-coverage measurement |
| BGL anomaly detection/UI | #139 and #144–#146, with measured detector results |
| Accuracy page and 65-question result | #171/#173 review and accepted report |
| Explain this block UI | #109 and its cited-summary integration |
| Our-model selection/comparison | #151–#153 and final #154 runs |

Story 10 is first to cut if capacity changes; Story 9 needs an explicit scope
decision. Release notes must reflect the Product Owner's final accepted scope,
not the presence of a proposed issue or a draft PR.

## Measured results available on merged main

Source: [docs/results.md](results.md) at preparation baseline f1e66d8.

| Measurement | Recorded result | Scope |
|---|---|---|
| Lookup-rule detector, hdfs_v1 test | Precision 0.995, recall 0.985, F1 0.990 | Held-out split; not a guarantee for arbitrary partial uploads |
| Lookup-rule detector, hdfs_v2 test | Precision 0.956, recall 1.000, F1 0.978 | Chronological test split |
| API question answering after US-4-T-8 | 30/30, average 3.8 s, recorded $0.080 per 100 questions | questions_v1, claude-haiku-5-5, November 19 run |

The app's default anomaly artifact is lookup-rule-hdfs-v1; the configured
MODEL_PATH determines the loaded artifact. A trained DeepLog model exists, but
its recorded F1 is lower on both HDFS splits and it is not the backend default.
LLM_MODEL controls the API model; inspect the final deployed configuration.

These are historical measurements from their named runs, not fresh release
benchmarks or current pricing estimates. Story 6's target was changed to 65
questions in [#137](https://github.com/stepm01/LogWhisperer/issues/137); the
61/65 report proposed in #173 was not merged at this preparation baseline.
Replace this section with the final accepted results and their exact set,
model, split and run references. Do not relabel 30/30 as 65-question accuracy.

## Known limits and unfinished checks

- The baseline judges complete HDFS blocks. Files cut through blocks can
  produce false flags; use the whole-block HDFS demo sample for rehearsal.
- A block without first_timestamp cannot be placed on the timeline. Old uploads
  need re-uploading to gain newer parser/timestamp fields; no backfill is implied.
- Only existing line-histogram buckets are returned. Text/level/block filters
  affect line counts independently of flagged-block counts, so an empty line
  bucket can contain an anomaly marker.
- Question answers show bounded evidence and can return I don't know or an
  unsupported explanation. An exact zero count remains a confirmed answer.
- A parsed BGL upload alone does not establish BGL detector support. The
  BGL_2k matcher benchmark also does not measure anomaly-detection accuracy.
- Live Q&A through the current Compose setup needs the #115 environment handoff:
  ANTHROPIC_API_KEY and LLM_MODEL are not presently forwarded to the backend.
- The existing minute-based end filter serializes :59, while BGL timestamps
  retain microseconds. Rehearse/fix the final second of a selected minute before
  claiming whole-minute BGL range coverage; see the reproduction in the checklist.
- Live streaming, user accounts and alerting are outside this release's scope.

## Running the release

Use the [README](../README.md) and the verified setup corrections from the
independent fresh-clone check. Prepare the required anomaly artifact, fixed
sample and backend credentials through documented, ignored configuration.
Defaults remain frontend 5173, backend 8000 and OpenSearch 9200.

Do not publish this draft as an installation-success claim. The independent
checker must follow the README alone on the final commit and record the result
in [release-checklist.md](release-checklist.md).

## Final publication fields

- Accepted main commit / v1.0 tag target: pending.
- Product Owner acceptance and sprint-review record: pending.
- Independent fresh-clone checker/date/result: pending.
- Final delivered and cut stories: pending PO confirmation.
- Final question/detector/model-comparison reports: pending.
- Published GitHub release URL: not published.
