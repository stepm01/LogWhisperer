---
id: US-7-T-1
story: US-7
sprint: 3
assignee: Stepan Muradkhanyan
estimate_hours: 6
---

# Summarize a flagged block's likely root cause in at most 5 cited sentences

## Description
Serves US-7 (get a root-cause summary for an anomaly; GitHub #7, task #107). Given one block of an uploaded file, this slice sends that block's log lines to the language model and returns a short explanation of what probably went wrong. Every sentence points at the line numbers it relies on, and the result says "insufficient evidence" instead of guessing. The summary endpoint (US-7-T-2) and the "Explain" button (US-7-T-3) will call it.

**Timing, stated openly:** this task file was written on 2026-11-18, after Sprint 3 ended (Nov 15), and is submitted late for Sprint 3. Our team adopted the course task workflow only this week, and my Sprint 3 pull requests had no task files.

Out of scope: the HTTP endpoint and caching (US-7-T-2), the frontend (US-7-T-3), and the hand check on 10 anomalies (US-7-T-5).

## Specs
- **New module `backend/app/ask/summary.py`:**
  - `fetch_block_lines(client, file_id: str, block_id: str) -> list[LogLine]` returns the block's lines in `line_no` order, at most `MAX_LINES = 200`. The search on the `logs` index filters on the term `file_id` and the term `block_ids`.
  - `summarize_block(block_id: str, lines: list[LogLine], client: anthropic.Anthropic, model: str | None = None) -> SummaryResult` asks the model and checks its answer in code.
  - `SummaryResult` has these fields:
    - `status`: `"summarized"` or `"insufficient_evidence"`;
    - `sentences`: a list of `{"text": str, "line_nos": list[int]}`;
    - `model`, `input_tokens`, `output_tokens`.
- **Prompt:** the model sees only this block's lines, one per line, with line number, timestamp, level, component, event ID and message. It never sees other blocks or the whole file (decisions.md §6). The system prompt describes a normal HDFS block's life (allocated, received, PacketResponder terminating, addStoredBlock), so the model can say what is missing or unusual.
- **Model call:** structured output (`client.messages.parse`) returns a status and sentences with cited line numbers. The model is `LLM_MODEL`, defaulting to `claude-haiku-5-5`, the same setting and default the query agent uses.
- **Checks in code:**
  - A sentence citing any line number that wasn't sent is dropped.
  - A sentence with no citation, or with empty text, is dropped.
  - At most 5 sentences are kept, in the model's order.
  - If no sentence survives, the result is `insufficient_evidence` with no sentences.
  - If the model itself answers `insufficient_evidence`, the result is `insufficient_evidence` with no sentences.
- **Edge cases:**
  - No lines (an unknown block) gives `insufficient_evidence` without calling the model.
  - A refusal or a truncated answer gives `insufficient_evidence`.
  - API failures raise the query agent's `LLMUnavailableError`.
  - A `block_id` that doesn't match `blk_-?\d+` raises `ValueError("block_id must look like blk_123.")` (the same message as `GET /api/logs`).

## Requirements
- Reuse `LLMUnavailableError` and `llm_model()` from `app/ask/query_agent.py`. Add no new dependencies.
- Send only the block's own lines to the model, never other blocks or whole files.
- Tests use a fake language-model client and a fake search client: no API key, network or OpenSearch in CI. Existing tests keep passing.
- Update the Story 7 row of `docs/decisions.md` §6, which still says Claude Haiku 4.5, to the model the app uses.

## Acceptance criteria
1. For a valid model answer, `summarize_block` returns `summarized` with at most 5 sentences, each citing at least one line number from the lines it was given.
2. A sentence that cites a line number not in the given lines is dropped.
3. A sentence with no citation, or with empty text, is dropped.
4. When the model returns more than 5 valid sentences, only the first 5 are kept.
5. When no sentence survives the checks, or the model answers `insufficient_evidence`, the result is `insufficient_evidence` with no sentences.
6. The model's input contains every given line's number and message and nothing from other blocks. `fetch_block_lines` searches for exactly that file and block, sorted by `line_no`, with at most 200 lines.
7. With no lines, `summarize_block` returns `insufficient_evidence` without calling the model. A refusal also returns `insufficient_evidence`, and an API error raises `LLMUnavailableError`.
8. A malformed `block_id` raises `ValueError` with "block_id must look like blk_123.".
