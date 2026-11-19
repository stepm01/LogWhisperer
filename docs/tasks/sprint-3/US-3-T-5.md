---
id: US-3-T-5
story: US-3
sprint: 3
assignee: Austin Lien
estimate_hours: 3
---

# Browse a file's stored anomaly scores with stable pagination

## Description

Serves US-3 (see unusual log sequences flagged; GitHub story #3, task #63).
The frontend needs to retrieve an uploaded file's scored blocks, filter to the
stored flagged verdict, and page through tied scores without losing the exact
count or the scoring model's name. This task adds the read-only anomalies
endpoint, its query builder and its OpenSearch reader.

Austin delivered the implementation and tests in merged PR
[#121](https://github.com/stepm01/LogWhisperer/pull/121), commit
`63344c396fe55380461938f0d5793708dcbef560`. The three-hour estimate is the original
implementation estimate in #63, not the time to write this document. Scoring
uploads, training/loading models, writing anomaly documents, frontend panels,
the later timestamp fields (#98 / #136) and histogram flagged counts (#143)
are outside this task. This retrieval task is distinct from US-4-T-3's
query-answer generation in PR #118.

**Retrospective task-file submission:** written on 2026-11-19, after the code
and tests were committed and PR #121 merged, for the course app's separate
task-file PR recovery flow. The app grades the original code PR; this new PR
adds documentation only. The spec-first history was not followed and the
existing tests retain their original names without the task-ID prefix. This
file does not claim otherwise or rewrite/backdate that history.

## Specs

- `GET /api/anomalies` is registered by `backend/app/main.py` using the router
  in `backend/app/api/anomalies.py`. Required `file_id` scopes the request to
  one upload. Optional parameters are `flagged_only` (boolean, default `true`),
  `page` (integer at least 1, default 1) and `page_size` (integer 1–200,
  default 50).
- A successful response is HTTP 200 with `total`, `page`, `page_size`, `model`
  and `items`. The original item fields are `block_id`, `score`, `flagged`,
  `first_line`, `last_line` and `line_count`. Internal document fields such as
  `file_id` and `model` are not added to each API item. Fields introduced by
  later tasks are not attributed to this implementation.
- `total` is the exact number of blocks matching the file/flag filter across
  every page. Sort by `score` descending, then `block_id` ascending to make
  ties deterministic. `flagged_only=true` selects the stored `flagged: true`
  value, not a threshold inferred from the score; `false` returns all scores.
- The pure function
  `build_anomalies_query(file_id: str, flagged_only: bool = True) -> dict`
  in `backend/app/search/anomalies.py` constructs a new query without I/O.
  It scopes hits/model metadata to the file, requests exact totals, and keeps
  the optional flagged hit filter separate from the model-name aggregation.
  Mutating one returned query cannot change future queries or global fields.
- `read_anomalies(file_id, page, page_size, flagged_only=True)` returns
  `(total, model, items)` from the stored `anomalies` index. It does not run or
  load a scoring model. `get_anomaly_reader` supplies it as a FastAPI
  dependency so endpoint tests can substitute a fake.
- Retain the file's scoring model when no flagged blocks match or a requested
  page has no items. Unknown files, files without scored blocks, or a missing
  `anomalies` index return `total: 0`, `model: ""` and `items: []`.
- Pages inside the 10,000-result window use offset pagination. Deeper pages
  preserve the same filters and stable sort, obtain count/model metadata,
  and seek with both score and block ID through `search_after`. A page past
  the known total returns an empty page without seeking, even for an
  arbitrarily large page number.
- If seek results disappear while the reader is moving to a deep page, raise
  an error rather than looping or returning a plausible incomplete page.
  Disable partial search results and reject timeouts, failed shards and
  inexact total counts wherever totals are required.
- Missing/invalid request parameters use FastAPI's default HTTP 422 validation
  body and do not call the reader. Search failures/incomplete results use
  HTTP 500 with `{"detail": "Internal Server Error"}`. Other not-found errors
  are not silently converted into an empty index.
- Retrieval creates and closes its own OpenSearch client on successful reads,
  missing-index results and failures. Tests replace its transport/client;
  they require no running OpenSearch instance or model file.

## Requirements

- Preserve the existing `anomalies` index/document identities and the agreed
  endpoint error shape. Read scores rather than recomputing them; do not
  change upload, parsing, scoring, training or question-answer behavior.
- Use the existing FastAPI, Pydantic and OpenSearch dependencies. Keep the
  reader injectable and query construction pure; no new dependencies or
  live service, dataset or API key is required in tests.
- Keep source data, credentials, model files and `.env` values outside Git.
- Existing acceptance tests are in `backend/tests/test_anomalies.py` in #121.
  They exercise the real endpoint/query/reader with a fake dependency or
  mocked OpenSearch transport. The mapping below refers to their original
  names and does not claim that this specification preceded them.
- Run `pytest` and `ruff check .` from `backend/`. Tests from the original
  code merge and current regression checks validate the recovery document's
  claims; no live search performance measurement is claimed.

| Criterion | Existing test in `test_anomalies.py` |
|---|---|
| 1 | `test_defaults_and_exact_frontend_response_shape` |
| 2 | `test_parameters_reach_reader` |
| 3 | `test_bad_parameters_fail_before_search` |
| 4 | `test_query_scopes_hits_and_model_to_the_file_with_stable_ties` |
| 5 | `test_queries_are_independent_and_do_not_mutate_global_fields` |
| 6 | `test_first_last_empty_and_out_of_range_pages`; `test_page_at_result_window_boundary_uses_one_request`; `test_deep_pages_seek_with_score_and_block_id_and_keep_the_same_filters` |
| 7 | `test_empty_response_preserves_reader_model_name`; `test_first_last_empty_and_out_of_range_pages` |
| 8 | `test_missing_index_returns_the_agreed_empty_response`; `test_first_last_empty_and_out_of_range_pages` |
| 9 | `test_search_errors_use_fastapi_default_shape`; `test_partial_results_are_rejected_in_every_retrieval_phase`; `test_other_search_failures_propagate_and_close_the_client` |
| 10 | `test_first_last_empty_and_out_of_range_pages`; `test_missing_index_returns_the_agreed_empty_response`; `test_other_search_failures_propagate_and_close_the_client` |
| 11 | `test_arbitrarily_large_empty_page_only_counts_without_seeking` |
| 12 | `test_a_file_changing_during_seek_fails_instead_of_looping` |

## Acceptance criteria

1. With a valid `file_id` and no optional parameters, the endpoint calls the
   reader with page 1, size 50 and flagged-only true, and returns the documented
   original response fields with the reader's exact total and model.
2. Valid explicit page, page-size and flagged-only values reach the reader
   unchanged and are reflected in the response's pagination fields.
3. Missing `file_id`, invalid booleans, pages below 1, or page sizes outside
   1–200 return HTTP 422 before the reader is called.
4. The query scopes hits/model metadata to the requested file, filters by the
   stored flagged verdict when requested, and sorts by descending score with
   ascending block ID as the tie-breaker.
5. Modifying any returned query's filters, sort, source fields or aggregation
   does not change subsequent query-builder output.
6. Normal, boundary and deep-page retrieval preserves the same count, filters
   and score/block-ID ordering, using both sort values when seeking past the
   result window.
7. An empty filtered result or out-of-range page retains a known scoring model
   instead of replacing its name with an empty string.
8. A missing `anomalies` index or file with no stored scores returns the agreed
   empty result: zero total, empty model and no items.
9. Search failures and incomplete results are rejected rather than returned
   as successful partial/empty results; the endpoint uses the default HTTP 500
   error body.
10. The reader closes its search client after successful retrieval, a missing
    index or another search failure.
11. An arbitrarily large page beyond the exact total returns an empty page
    after one count/model request, without performing seek requests.
12. A disappearing deep-page seek result raises an error rather than looping
    or returning a misleading page.
