---
id: US-7-T-2
story: US-7
sprint: 3
assignee: Andre Ballesteros
estimate_hours: 3
---

# Return and cache a cited block summary through the API

## Description
Serves US-7 (get a root-cause summary for an anomaly; GitHub #7, task #108).
The checked summary generator from US-7-T-1 is already merged, but the frontend
has no HTTP endpoint for it. This slice exposes one block's summary and caches
the checked result by file, block and model so reopening it does not spend
another language-model call.

**Timing, stated openly:** this task file was written on 2026-11-18 after the
team adopted the course-task workflow. Sprint dates remain unset in the current
planning record. Implementation starts only after this specification is
committed alone and its base tag is pushed.

Out of scope: the frontend **Explain** button (US-7-T-3), changing the summary
prompt or citation checks from US-7-T-1, broader summary regression work
(US-7-T-4), and the hand check on ten anomalies (US-7-T-5).

## Specs
- **Endpoint:** `GET /api/anomalies/{block_id}/summary?file_id=<file>`.
  `file_id` is required. The endpoint accepts any block that exists in that
  file; the anomaly frontend normally calls it for flagged blocks, but the API
  does not perform a second `flagged` check.
- **Successful response:** HTTP 200 with exactly `status`, `sentences`, `model`
  and `took_ms`:
  ```json
  { "status": "summarized",
    "sentences": [
      { "text": "The block was allocated but never stored.",
        "line_nos": [69736, 69737] }
    ],
    "model": "claude-haiku-5-5",
    "took_ms": 1840 }
  ```
  `status` is `summarized` or `insufficient_evidence`. The latter always has an
  empty `sentences` list. `took_ms` is the whole endpoint time in nonnegative
  integer milliseconds. Token usage is not part of this endpoint's response.
- **Checked generator:** on a cache miss, read the block's lines with
  `fetch_block_lines`, then call `summarize_block` from
  `backend/app/ask/summary.py`. Returned sentences and citations are the checked
  `SummaryResult`; the endpoint never accepts model text directly.
- **Cache:** the OpenSearch index `summaries` stores one document per
  `(file_id, block_id, model)`. Its `_id` is
  `"{file_id}:{block_id}:{model}"`. Both `summarized` and
  `insufficient_evidence` are stored. A cache hit returns the stored result
  without fetching block lines or calling the model. Changing `LLM_MODEL`
  selects a different cache document.
- **`summaries` mapping:** `file_id`, `block_id`, `model` and `status` are
  `keyword`; `sentences` is an object whose `text` is `text` and whose
  `line_nos` are `integer` values. A missing `summaries` index or missing
  document is a cache miss. The writer creates the index before storing and
  waits for the document to be visible to later requests.
- **Errors:** a malformed `block_id` returns
  `400 {"detail":"block_id must look like blk_123."}`. A missing `file_id`
  uses FastAPI's default 422. No lines for that `(file_id, block_id)`, including
  a missing `logs` index, returns
  `404 {"detail":"Block not found in this file."}` without a model call.
  A language-model outage returns
  `502 {"detail":"The language model is unavailable."}`. OpenSearch failures,
  invalid cached documents and cache-write failures return
  `500 {"detail":"Internal Server Error"}`; no uncached result is returned as
  though it were saved.
- **Dependencies:** the endpoint receives the language-model client through the
  existing `get_llm_client` dependency and one OpenSearch client through a new
  dependency. The endpoint-owned search client is closed after every request,
  including cache hits and errors.
- **Files:** new `backend/app/api/summaries.py` and
  `backend/app/search/summaries.py`; router registration in
  `backend/app/main.py`; the index and HTTP contracts in `AGENTS.md`; tests in
  `backend/tests/test_summary_api.py` and
  `backend/tests/test_summary_storage.py`.

## Requirements
- Depends on merged US-7-T-1 / #107. Reuse `fetch_block_lines`,
  `summarize_block`, `SummaryResult`, `SummarySentence`, `llm_model` and
  `LLMUnavailableError`; do not duplicate or weaken their citation checks.
- Add no dependency and do not change the existing `/api/ask`, `/api/anomalies`
  or summary-generator contracts.
- Add the finalized `summaries` mapping and summary endpoint to `AGENTS.md` in
  the implementation pull request.
- Tests replace Anthropic and OpenSearch with fakes. CI needs no API key,
  network call, model file or OpenSearch service.
- Every acceptance criterion has at least one committed test whose name starts
  with `test_US_7_T_2_`. Existing backend tests keep passing.
- Run `pytest` and `ruff check .` from `backend/` before review. The pull request
  requires a teammate's approval and a merge commit.

## Acceptance criteria
1. A cache miss for an existing block returns HTTP 200 with the checked
   `summarized` status, cited sentences, configured model and integer `took_ms`,
   then stores that exact checked result.
2. A request may summarize an existing block without checking its anomaly
   verdict; its line lookup remains scoped to the requested file and block.
3. A second request for the same file, block and model returns the cached result
   without fetching log lines or calling the language model. A different model
   uses a different cache key.
4. An `insufficient_evidence` result has no sentences, is cached, and a second
   request returns it without calling the model.
5. An unknown block or missing `logs` index returns the exact 404 response and
   neither calls the model nor writes the cache.
6. A malformed block ID returns the exact 400 response before cache or model
   I/O, and a missing `file_id` returns FastAPI's default 422.
7. A model outage returns the exact 502 response. Search, invalid-cache and
   cache-write failures return 500 without returning a guessed or falsely
   cached summary.
8. The `summaries` index mapping, document ID and stored source match the
   contract above for both statuses; a missing cache index/document is a normal
   cache miss.
9. All endpoint paths, including cache hits and errors, close the injected
   search client, and the complete test suite runs without external services or
   credentials.
