---
id: US-4-T-4
story: US-4
sprint: 3
assignee: Gantamir
estimate_hours: 3
---

# Answer a plain-English question about an uploaded file through POST /api/ask

## Description
Serves US-4 (ask a question in plain English; GitHub #4, task #69). Today the query agent (`generate_query`, #67) and the answer step (`generate_answer`, #68) exist only as Python functions. This slice exposes them as one HTTP endpoint, so the question box (US-4-T-6, Andre) and the evaluation runner (US-4-T-5, Stanley) can call them. It validates the request, calls the two functions in order, and turns their results and errors into HTTP responses.

**Timing, stated openly:** this task file was written on 2026-11-18, after Sprint 3 ended (Nov 15), and is submitted late for Sprint 3. Our team adopted the course task workflow only this week.

Out of scope: the question box and answer panel (US-4-T-6), tests of the query agent itself (US-4-T-7), the evaluation runner, and Docker Compose and `.env.example` settings for the language model (Setup 10, #115). Rate limiting, authentication and caching are not part of this task.

## Specs
- **New module `backend/app/api/ask.py`** with a router included in `backend/app/main.py`.
- **`POST /api/ask`**, JSON body `{"file_id": str, "question": str}`:
  - `200` `{"status": "answered" | "no_match" | "unsupported", "answer": str, "query": object | null, "lines": [LogLine, at most 20], "model": str, "usage": {"input_tokens": int, "output_tokens": int}, "took_ms": int}`. The first five fields are the fields of `AnswerResult` from `generate_answer`; `took_ms` is the endpoint's wall-clock time in whole milliseconds.
  - `400` `{"detail": "Question is empty."}` for a question that is empty or only whitespace.
  - `502` `{"detail": "The language model is unavailable."}` when the query agent or the answer step raises `LLMUnavailableError`.
  - `422` (FastAPI's default) when `file_id` or `question` is missing or not a string.
  - An unsafe query (`UnsafeQueryError`), an OpenSearch failure, or an incomplete search result returns `500 {"detail": "Internal Server Error"}`. The endpoint never returns a guessed answer in these cases.
- **Both steps run, in order:** the endpoint reads the file context (`get_file_context(file_id)`), runs the query step (`generate_query`), then the answer step (`generate_answer`, given the request's search client). An unsupported question returns `status: "unsupported"` and `query: null`, and no search runs.
- **Unknown file:** when `get_file_context(file_id).lines_total` is `0`, the endpoint returns `200` with `status: "no_match"`, `answer: "I don't know."`, `lines: []` and `query: null`. The language model is not called.
- **Dependencies, so tests need no API key or OpenSearch:** the language model client comes from the existing `get_llm_client`. The file context reader and the search client come from two new dependency functions in `ask.py`, `get_context_reader` and `get_answer_search_client`. The search client is closed after the request.

## Requirements
- Reuse `generate_query`, `generate_answer`, `get_file_context`, `LLMUnavailableError`, `AnswerResult` and `LogLine`. Do not change their behavior or signatures.
- The endpoint checks for an empty question itself and answers `400` before calling either step. `UnsafeQueryError` is a subclass of `ValueError`, so the endpoint must not turn every `ValueError` into a `400`: an unsafe query is a `500`.
- No new dependencies. Errors use FastAPI's default `{"detail": ...}` shape.
- Add the final `POST /api/ask` contract and the new interface names to `AGENTS.md` in the same pull request.
- Tests use fake clients only: no API key, network or OpenSearch in CI. Existing tests keep passing.

## Acceptance criteria
1. A valid request with fake clients returns `200` with `status`, `answer`, `query`, `lines`, `model`, `usage` and `took_ms`, and the values equal the fake `AnswerResult`'s (token counts appear under `usage`). `took_ms` is an integer of at least 0.
2. A question that is empty or only whitespace returns `400` with "Question is empty.", and neither the model nor the search is called.
3. When the query step raises `LLMUnavailableError`, the response is `502` with "The language model is unavailable."
4. When the answer step raises `LLMUnavailableError`, the response is `502` with "The language model is unavailable."
5. An unsupported question returns `200` with `status: "unsupported"` and `query: null`, and no search is run.
6. A file with `lines_total` of `0` returns `200` with `status: "no_match"` and "I don't know.", and the language model is not called.
7. A request missing `file_id` or `question` returns `422`.
8. When the search raises an error, the response is `500` and contains no answer.
9. When the answer step raises `UnsafeQueryError`, the response is `500` and contains no answer.
10. The search client created for a request is closed after the response, including when the request fails.
