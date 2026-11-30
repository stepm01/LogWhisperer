# Test report: LogWhisperer v1.0

**Date:** November 29, 2026
**Commit tested:** `main` at `d0e9cb7` (after merging #180, #183, #185, #188, #189, #190 and #176)
**Tested by:** Stepan (@stepm01), with Claude Code. The release owner is Austin, so this fresh-clone check is independent of him, as #155 requires.
**Plan:** [test-plan.md](test-plan.md)

## Summary

| Area | Result |
|---|---|
| Automated tests in CI (4 jobs) | **Pass:** 1,060 passed, 3 skipped, 0 failed |
| End-to-end checks on real data | **Pass:** 24 of 24 |
| Fresh-clone setup with Docker Compose | **Runs from a fresh checkout with prepared prerequisites.** The README-only build and model export still need a rerun; one setup problem found (below) |
| Performance | **Pass:** 100,001-line upload in 7.4–8.7 s (limit 60 s) |
| Model and question evaluation | HDFS F1 0.990 / 0.978, BGL F1 0.678, questions 61/65 |

Release criterion 1 (all CI jobs pass on the release commit) is met. No open defect blocks a Must story; known problems are listed in the [release summary](release-summary.md#known-bugs-and-problems).

## 1. Automated tests

CI run on `d0e9cb7`: [actions/runs/46320267975](https://github.com/stepm01/LogWhisperer/actions/runs/46320267975)

| Job | Lint | Tests |
|---|---|---|
| Backend (`ruff check .`, `pytest`) | Pass | 688 passed, 1 skipped |
| Training (`ruff`, `pytest training/tests`) | Pass | 108 passed |
| Eval and scripts (`ruff`, `pytest eval/tests scripts/tests`) | Pass | 163 passed, 2 skipped |
| Frontend (`eslint`, `npm run build`, `npm test`) | Pass | 101 passed in 12 files; build passes |

The same suites were rerun locally on macOS (Python 3.11 venv, Node 20). Results matched, except that eval and scripts ran 165 with none skipped, because the locally available sample files enable two tests CI skips.

**Skipped tests:** the backend skip and the two eval/scripts skips need dataset files that CI doesn't download. No test needs OpenSearch or an API key.

## 2. End-to-end checks on real data

Environment: the backend (FastAPI) and frontend (Vite) from `main`, OpenSearch 2.19.7 in Docker, `claude-haiku-5-5`, and the model files `lookup-rule-hdfs-v1` and `lookup-rule-bgl-v2`. Files: `data/samples/hdfs_demo.log` (SHA-256 `f214240d…`) and `data/samples/bgl_demo.log` (`22ded835…`); both hashes match `scripts/README.md`. Before the run, `python -m eval.verify` re-verified all 30 v1 and 65 v2 expected answers against the HDFS sample, independently of the model.

| # | Story | Check | Expected | Actual | Result |
|---|---|---|---|---|---|
| 1 | 1 | Upload `hdfs_demo.log` | 201, format `hdfs`, 100,001 lines | 201, `hdfs`, 100,001 parsed, 0 unparsed, 5,131 blocks, 146 flagged | Pass |
| 2 | 1 | Browse all lines | total 100,001 | 100,001 | Pass |
| 3 | 2 | Level filter WARN | 3,371 (verified sample count) | 3,371 | Pass |
| 4 | 2 | Keyword + level + time combined ("PacketResponder", INFO, 21:00–21:10) | Nonzero, smaller than each filter alone | 360 | Pass |
| 5 | 2 | Keyword with no matches | total 0, empty state | 0 | Pass |
| 6 | 2 | Invalid `start` | 400 "start must be an ISO 8601 date-time." | Same | Pass |
| 7 | 3 | `GET /api/anomalies` | 146 flagged, model `lookup-rule-hdfs-v1`, sorted by score | 146, `lookup-rule-hdfs-v1`, scores 1.0 | Pass |
| 8 | 3 | Filter by a flagged block | Only that block's lines | 21 lines for `blk_-1009284756580063377` | Pass |
| 9 | 5 | Histogram, automatic interval | ≤ 200 buckets; totals add up to all lines; flagged adds up to 146 | `15m`, 155 buckets, 100,001 lines, 146 flagged, WARN 3,371 | Pass |
| 10 | 4 | Ask "How many log lines are in this file?" | 100001 (q001) | "This file contains 100001 log lines", 20 evidence lines | Pass |
| 11 | 4 | Ask "How many ERROR lines are in this file?" | 0, no citations (q003) | "There are 0 matching log lines.", 0 lines | Pass |
| 12 | 4 | Ask "How many WARN lines were emitted by dfs.FSDataset?" | 58 (q007) | "dfs.FSDataset emitted 58 WARN lines…" with evidence | Pass |
| 13 | 4 | Ask "Which block had the most log lines from 21:00:00 through 21:10:00 UTC?" | `blk_5418505422300716108` (q016) | Same block, "16 of the 776 matching lines" | Pass |
| 14 | 4 | Ask an empty question | 400 "Question is empty." | Same | Pass |
| 15 | 7 | Summary of a flagged block | `summarized`, ≤ 5 sentences, citations inside the block | `summarized`, 4 sentences with line citations; 8.1 s uncached | Pass |
| 16 | 7 | Summary of a block not in the file | 404 "Block not found in this file." | Same | Pass |
| 17 | 7 | UI: Explain → click "Line 9575" | Table opens the right page and highlights the line | Page 192, row 9,575 highlighted (`row-focused`) | Pass |
| 18 | 6 | `GET /api/accuracy` and the Accuracy page | 61/65, detector splits shown | 93.8% (61 of 65), hdfs_v1 0.990, hdfs_v2 0.978 | Pass |
| 19 | 8 | Upload `bgl_demo.log` | 201, format `bgl`, nodes scored with the BGL model | `bgl`, 99,988 parsed, 12 unparsed, 7,047 nodes, 3,091 flagged | Pass |
| 20 | 8 | BGL anomalies | Model `lookup-rule-bgl-v2`, `bgl_node_…` IDs | `lookup-rule-bgl-v2`, 3,091, e.g. `bgl_node_R00-M1-N4-C:J08-U01` | Pass |
| 21 | 8 | BGL level filter FATAL | Nonzero | 20,653 | Pass |
| 22 | 8 | BGL histogram | BGL levels, flagged adds up to 3,091 | `6h`, 57 buckets, levels ERROR/FAILURE/FATAL/INFO/SEVERE/WARNING, 3,091 flagged | Pass |
| 23 | 8 | Ask on BGL "How many FATAL lines are in this file?" | 20,653 | "The file contains 20653 FATAL lines" | Pass |
| 24 | 8 | UI on the BGL file | "Unusual nodes", BGL levels in filters and chart, nothing broken | As expected (screens checked in the browser) | Pass |

The 3,091 flagged nodes match the v2 result recorded in [results.md](results.md). Rule v1 would flag 4,894, which confirms that the upload applies v2's counted events and cap.

## 3. Fresh-clone check (Docker Compose, README only)

| Field | Record |
|---|---|
| Checker | Stepan (not the release owner) |
| Date and OS | November 29, 2026; macOS, Docker Desktop |
| Commit | `d0e9cb7` from a new `git clone` of `main` |
| Steps | `cp .env.example .env` with an API key, copy the two model files into `models/`, then `docker compose up -d` |
| Result | **App works; README-only gate still open** (see deviations). Health ok; HDFS upload 201 (146 flagged) in 7.4 s; BGL upload 201 (3,091 flagged) in 6.7 s; Ask answered 58 for q007 with `claude-haiku-5-5`; Accuracy 61/65; the BGL page renders in the browser |
| Key in the container | `ANTHROPIC_API_KEY` present; `LLM_MODEL` empty, so the default is used; `BGL_MODEL_PATH=/models/bgl_lookup.json`. This confirms #190 and #189. |

**Deviations from a pure README run:**

- **Base images:** pulling `node:20-slim` and `python:3.11-slim` from Docker Hub timed out on this network, so the images weren't rebuilt. The existing local images from November 12 were reused. The only dependency change since then is test-only frontend devDependencies (#125), so runtime behavior is the same.
- **Model files** were copied from the existing export instead of rerunning `training/export_lookup_model.py` and `export_bgl_lookup_model.py`. Both exporters are covered by CI tests, and the model results are in results.md.

**Problem found (known problem 9):** with an existing `frontend-node-modules` volume, the frontend container exited with "Cannot find package 'vitest'". The volume still held the old dependencies, and `vite.config.ts` imports Vitest's config. `docker compose run --rm --no-deps frontend npm ci` fixed it, and the README now says so. A first-time clone with no existing volume doesn't hit this.

## 4. Performance

| Check | Limit | Result |
|---|---|---|
| Upload and index `hdfs_demo.log`, 100,001 lines (Story 1) | < 60 s | 8.7 s local backend, 7.4 s in Docker |
| Upload `bgl_demo.log`, 100,000 lines | < 60 s | 7.5 s local, 6.7 s in Docker |
| Histogram on `hdfs_demo.log` (Story 5, from #101 / PR #179) | Page doesn't freeze | 0.119 s first request, 0.016–0.021 s warm; a 1M-line HDFS slice took 0.220 s and rendered without freezing |
| Ask, end to end | — | 3.7–7.1 s per answer |

## 5. Model and question evaluation (recorded in results.md)

| Measure | Split or set | Result |
|---|---|---|
| HDFS detector `lookup-rule` | hdfs_v1 test | P 0.995, R 0.985, F1 0.990 |
| HDFS detector `lookup-rule` | hdfs_v2 test (chronological) | P 0.956, R 1.000, F1 0.978 |
| BGL detector rule v2 | bgl_v1 test (chronological) | P 0.829, R 0.574, F1 0.678 (v1: F1 0.107) |
| Question answering, `claude-haiku-5-5` | questions_v1 (30) | 30/30 |
| Question answering, `claude-haiku-5-5` | questions_v2 (65) | 61/65 (93.8%) on Nov 20; 64/65 (98.5%) on Nov 29 through `/api/ask` (#193) |
| Root-cause summaries, hand check | 10 flagged HDFS blocks | 6 of 7 summaries correct, 1 partly correct; 3 "insufficient evidence"; every citation is a real line |
| Fine-tuned query model (Story 10) | 32 validation pairs | 32/32 valid, safe and correct |
| Fine-tuned query model (Story 10), through `/api/ask` | questions_v2 (65), Nov 29 (#193) | 33/65 (51%): counts 19/26, lists 10/18, times 0/12, yes/no 4/9; no unsafe query ran |

## 6. Defects found during release testing

| Defect | Severity | Status |
|---|---|---|
| Stale `frontend-node-modules` Docker volume breaks the frontend after dependency changes | Medium (setup) | Workaround documented in the README; known problem 9 |
| BGL end-of-minute time filter misses the last second's sub-second lines (from #176) | Low | Known problem 1; backlog |
| Timeline flag markers overlap; BGL legend says "blocks" | Low (visual) | Fixed in #186, waiting for review |

No defect blocks a Must story.
