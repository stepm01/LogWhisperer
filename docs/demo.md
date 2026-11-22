# Release demo script (draft)

Prepared November 21, 2026 for #155. This is a rehearsal plan, not a record of
a completed release check. The release tag, accepted scope and final results
must be filled from the final main commit before presenting.

## Rehearsal prerequisites

1. Follow the [README](../README.md) from a clean clone. A teammate other than
   Austin must complete and record the check in
   [release-checklist.md](release-checklist.md).
2. Generate models/baseline_lookup.json and the whole-block
   data/samples/hdfs_demo.log using the documented training/data scripts.
   Model export currently needs host Python 3.11+ and the training dependencies;
   Docker alone is not sufficient for that preparation step.
3. Confirm the sample SHA-256 is
   f214240dec34a90d3c7ccc130491c8ee745c4a1bfd16a18cf147a377fb9ef2c4.
   Independently verify the questions before the rehearsal:

   ```bash
   python -m eval.verify --questions eval/questions_v1.jsonl
   ```

4. Start the app with Docker Compose and wait for a healthy OpenSearch/backend.
   Open http://localhost:5173 and check http://localhost:8000/api/health.
5. Use real data: turn off VITE_MOCK_ASK, VITE_MOCK_ANOMALIES and
   VITE_MOCK_HISTOGRAM for the live demonstration, then rebuild/restart the
   frontend as required. If showing a development fixture, label it explicitly
   and exclude it from the release verification result.
6. Confirm ANTHROPIC_API_KEY and LLM_MODEL reach the backend process without
   printing the key. **Current setup gap:** the checked-in Compose backend
   environment forwards OpenSearch/model-file settings but does not forward
   those two LLM settings. #115 owns the handoff. Record a blocked live-Q&A
   rehearsal until the documented setup works; do not claim README-only success.

Avoid changing the sample, model or configuration between rehearsal and the
presentation. Never include keys, .env contents, datasets or model files in Git
or presentation screenshots.

## HDFS flow (about five minutes)

1. **Upload:** choose hdfs_demo.log. Show the file's name and line counts.
   The fixed sample has 100,001 lines from 5,131 complete blocks; the expected
   line-level counts are 96,630 INFO, 3,371 WARN and zero ERROR. The source is
   [scripts/README.md](../scripts/README.md), independently checked by eval.verify.
   Record the actual model name/flagged count during rehearsal; do not substitute
   labeled anomalies or synthetic scores for the model's verdicts.
2. **Browse and filter:** choose WARN, inspect a line, then clear the filter.
   Explain that raw text is retained. Choose one actual flagged block and show
   that its log-table filter stays in the URL. Choose the block in rehearsal;
   no hard-coded anomaly count or unverified block is assumed here.
3. **Timeline:** show total, WARN and ERROR and inspect a bucket's UTC values.
   Diamonds count flagged blocks by their first timestamp. Text/level/block
   filters affect line counts; the flagged count is file-wide within the time
   range. A zero-line bucket may therefore still have a marker.
4. **Range selection, only after #166 merges:** drag over an interesting range,
   show From/To and the table/count update, then Clear range. The keyboard path
   is documented in the chart. Confirm BGL subsecond boundary behavior before
   using this step on BGL; see the checklist's open checks.
5. **Ask:** clear table filters, ask the exact verified questions below and
   inspect the answer's model label, supporting lines and Show query. Cited-line
   buttons reveal the supplied evidence in the log table. Questions use their
   own stated constraints; the question box does not inherit the table filters.

| ID | Ask exactly | Independently verified answer |
|---|---|---|
| q001 | How many log lines are in this file? | 100001 |
| q003 | How many ERROR lines are in this file? | 0 |
| q007 | How many WARN lines were emitted by dfs.FSDataset? | 58 |
| q016 | Which block had the most log lines from 2008-11-09 21:00:00 through 21:10:00 UTC, inclusive? | blk_5418505422300716108 |

These questions and answers come verbatim from the record fields in
[questions_v1.jsonl](../eval/questions_v1.jsonl). All 30 records were reverified
against the fixed sample during this draft's preparation. This verifies the
expected answers; it is not a live model run. Exact-zero q003 is answered with
zero and no citations, rather than I don't know. Nonzero answers cite supplied
evidence; the table above does not prescribe the model's sentence wording.

## Optional feature segments

- **BGL:** add only after the final BGL sample, matcher, detector/scoring and UI
  have merged and passed rehearsal. Use label-free bgl_demo.log from #139 and
  record its actual coverage/results. BGL_2k is a parser benchmark, not the final
  contiguous demo or detector-quality proof. Never upload its labels as features.
- **Model toggle:** add after #152/#153 integrate. Ask the same verified question
  with each model and show actual backend-reported provenance. Use the agreed
  query/answer-stage wording and the final #154 comparison; no made-up local
  model speed, accuracy or cost is presented.
- **Root-cause explanation:** add after the Explain this block UI and its checked
  summary flow merge. Use a rehearsed block and verify every cited line. The
  summary endpoint alone does not establish that the frontend workflow shipped.
- **Accuracy page:** add after #171 and the accepted saved report merge. Present
  the report's question set, evaluated model and detector split, keeping the
  sample size visible. A 30-question score is not the 65-question result.

## If the live demo fails

State the actual error and use the normal retry or a wider/cleared filter. Keep
model outages, no matching evidence and a confirmed zero count distinct. A
recorded successful rehearsal or clearly labeled fixture can demonstrate the
interaction, but it cannot be counted as a successful live release check.

## Rehearsal record (fill before release)

- Main/release commit: pending.
- Date, presenter and independent checker: pending.
- Sample/model/configuration identifiers: pending.
- Chosen flagged block and expected supporting lines: pending verification.
- Features actually demonstrated and linked results: pending.
- Outcome and unresolved failures: not run yet.
