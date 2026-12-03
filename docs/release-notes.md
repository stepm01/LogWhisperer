# v1.0 release notes

Released December 2, 2026: [GitHub release](https://github.com/stepm01/LogWhisperer/releases/tag/v1.0), tag `v1.0` and branch `release/v1.0` on `main` at `2cbd96e`. Earlier tested candidate: `main` at `f0a0580` (November 30, after #182, #192, #194 and #195), where all 11 system test scenarios pass, Story 10 included; see the [test report](test-report.md#system-test-scenarios-on-the-release-candidate). The first full check, on `d0e9cb7` (November 29), is kept in the same report. The final candidate is retested before publishing. Prepared by Austin for #155; updated November 29 and 30 with the merged scope.

## What's in v1.0

LogWhisperer reads a system log, flags what looks unusual, and answers questions about it in plain English, always showing the log lines it used.

- **Upload and browse (Stories 1–2):** upload `.log` or `.txt` files up to 200 MB. HDFS and BGL are detected automatically. Browse parsed lines (unparsed ones keep their raw text) and filter by keyword, level and time.
- **Flagged blocks (Story 3):** every upload is scored by our anomaly model. HDFS blocks use `lookup-rule-hdfs-v1` and BGL nodes use `lookup-rule-bgl-v2`. Flagged blocks are listed with scores and highlighted in the table, and choosing one filters the table to its lines.
- **Plain-English questions (Story 4):** questions become a guarded OpenSearch query that is shown with the answer and up to 20 supporting lines. Nothing matching gives "I don't know."
- **Activity over time (Story 5):** a timeline of lines per bucket with warning and error series and flagged-block markers. Drag, or use the keyboard, to filter the table to a time range.
- **Accuracy (Story 6):** an Accuracy page with question accuracy (64/65) next to detector precision, recall and F1.
- **Explain this block (Story 7):** a short explanation of a flagged block. Every sentence cites lines you can click to jump to.
- **BGL logs (Story 8):** BGL is parsed, matched to 120 event templates, scored per node, and shown with BGL's own levels and "Unusual nodes".
- **Our fine-tuned model (Story 10):** the question box's **Query model** selector can use our own fine-tuned model (Qwen2.5-Coder-1.5B + LoRA) to write the query, run on your machine with `training/serve_query_model.py`. The API model stays the default: on the 65 evaluation questions it scored 64/65 and ours 33/65, at about a third of the cost.

- **Custom charts (Story 9):** pick **Chart: Lines / Bars** and the **Bucket size** (#186), and the choices are kept after a reload or in another file (#149, merged December 1). Grouping by level, component or event is in the histogram API (#195); a picker for it on the chart is in the backlog. See the [release summary](release-summary.md).

## Results

From [docs/results.md](results.md):

| Measurement | Result | Scope |
|---|---|---|
| HDFS detector, `lookup-rule` | F1 0.990 (P 0.995, R 0.985) | hdfs_v1 held-out test |
| HDFS detector, `lookup-rule` | F1 0.978 (P 0.956, R 1.000) | hdfs_v2 chronological test |
| BGL detector, rule v2 | F1 0.678 (P 0.829, R 0.574) | bgl_v1 chronological test; rule v1 was 0.107 |
| Question answering, `claude-haiku-5-5` | 30/30; 64/65 (98.5%) | questions_v1; questions_v2 |
| Root-cause summaries | 6 of 7 summaries correct, 1 partly; 3 "insufficient evidence" | Hand check of 10 flagged HDFS blocks |
| Our fine-tuned model, Qwen2.5-Coder-1.5B + LoRA (query step) | 32/32; 33/65 (51%) | 32 validation pairs ($0 on a free GPU); questions_v2 through the app, $0.028 vs $0.089 per 100 questions |

These come from the named runs. They aren't a guarantee for arbitrary files: the HDFS model judges whole blocks, and BGL recall is lower for failure types that appeared after the training period.

## Known limits

See the [release summary](release-summary.md#known-bugs-and-problems) for the full list. In short:

- The HDFS model gives more false flags on files cut through blocks. Use whole-block files.
- The BGL detector misses failure types it never saw in training (test recall 0.574).
- The BGL end-of-minute time filter can miss lines in the last second of the selected minute.
- Chart choices (bucket size, lines or bars) reset when the page reloads (#149).
- On BGL files the note under the chart still says "blocks" instead of "nodes".
- Asking questions needs a Claude API key in `.env`.
- Our fine-tuned model answers about half the questions correctly (none of the "when" questions) and needs its own server running. Keep the API model for real use.
- After frontend dependencies change, refresh the Docker frontend volume (see the README).
- Live streaming, user accounts and alerting are out of scope.

## Running the release

Follow the [README](../README.md):

1. `cp .env.example .env` and set `ANTHROPIC_API_KEY`.
2. Create the model files (`python training/export_lookup_model.py` and `python training/export_bgl_lookup_model.py`).
3. `docker compose up`.
4. Open <http://localhost:5173>.

Ports: frontend 5173, backend 8000, OpenSearch 9200. The [user guide](user-guide.md) explains each screen and [demo.md](demo.md) is the demo script.

## Publication

| Field | Value |
|---|---|
| Release commit / `v1.0` tag | `2cbd96e` (branch `release/v1.0` and tag `v1.0`, December 2, 2026) |
| Product Owner acceptance | At the Sprint 4 review, recorded in [sprint-4-scrum.md](sprint-4-scrum.md) |
| Fresh-clone check | Ran on November 29 (Stepan) with prebuilt images and copied model files, so the README-only gate is still open; see the [test report](test-report.md#3-fresh-clone-check-docker-compose-readme-only) |
| GitHub release URL | <https://github.com/stepm01/LogWhisperer/releases/tag/v1.0> |
