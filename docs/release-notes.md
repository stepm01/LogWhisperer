# v1.0 release notes (draft)

Updated November 26, 2026 for #155. The independent fresh-clone check and
Product Owner acceptance are pending. The release is planned for Sunday,
November 29, 2026.

## Candidate features

The current merged baseline supports HDFS uploads, raw/parsed log browsing,
text/level/time/block filters, stored block anomaly scores, cited question
answers, timeline range selection and cached, cited block-summary endpoints.
It also parses BGL fields, matches BGL events and counts flagged blocks by
time bucket.
These describe implemented pieces; final story acceptance and end-to-end
rehearsal are recorded separately in the release checklist.

The following remain pending in this preparation snapshot:

| Feature | Handoff before claiming it shipped |
|---|---|
| BGL anomaly scoring and screens | #145 and #180, followed by a real BGL rehearsal |
| Accuracy page and 65-question result | #171 and #173, followed by a Docker rehearsal |
| Explain this block UI | #109 if completed and accepted before release |
| Story 9 timeline options | #186 adds bucket size and bar view, subject to final integration |

Story 9 is planned as a partial release. Group-by and saved settings are in
the backlog. Story 10 produced a trained model (#182). Serving that model and
selecting it in the app are backlog items.

## Measured results available on merged main

Source: [docs/results.md](results.md) at preparation baseline f1e66d8.

| Measurement | Recorded result | Scope |
|---|---|---|
| Lookup-rule detector, hdfs_v1 test | Precision 0.995, recall 0.985, F1 0.990 | Held-out split; not a guarantee for arbitrary partial uploads |
| Lookup-rule detector, hdfs_v2 test | Precision 0.956, recall 1.000, F1 0.978 | Chronological test split |
| API question answering after US-4-T-8 | 30/30, average 3.8 s, recorded $0.080 per 100 questions | questions_v1, claude-haiku-5-5, November 19 run |

Pending release results include 61/65 (93.8%) on questions_v2 (#173) and
test precision 0.829, recall 0.574 and F1 0.678 for the BGL lookup-rule v2
detector on bgl_v1 (#185). The BGL score comes from the held-out split.
Verify runtime scoring separately in #145 and the release rehearsal.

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
- Final question and detector reports: pending.
- Published GitHub release URL: not published.
