---
id: US-4-T-3
story: US-4
sprint: 3
assignee: Austin Lien
estimate_hours: 4
---

# Explain guarded log search results with checked line citations

## Description

Serves US-4 (ask a question about an uploaded log in plain English; GitHub
story #4, task #68). After the query agent produces a guarded OpenSearch query,
the answer step executes it and returns a short explanation supported by real
log-line citations. It handles counts, matching lines and aggregation results
without sending the uploaded file to the language model.

This task's implementation and tests were delivered by Austin in merged PR
[#118](https://github.com/stepm01/LogWhisperer/pull/118), commit
`0f9c05a605801e818a343ac739e616ab1dd7ce9a`. The four-hour estimate is the original
implementation estimate in #68, not an estimate for writing this document.
Query generation (#67), the HTTP ask endpoint (#69), frontend question controls,
evaluation and root-cause summaries are outside this task.

**Retrospective task-file submission:** this document was written on
2026-11-19, after the implementation was committed and PR #118 merged. It is
submitted for Sprint 3 through the Repo Metrics app's separate task-file PR
recovery flow. It does not claim a spec-first history. The existing tests retain
their original names, without the task-ID prefix. This PR adds documentation
only; the app grades the code and tests in #118. No history is rewritten or
backdated to satisfy the original process requirements.

## Specs

- The public Python interface in `backend/app/ask/answer_agent.py`, exported by
  `backend/app/ask/__init__.py`, is
  `generate_answer(question, file_id, query_result, client, *, search_client=None)
  -> AnswerResult`. It consumes the query agent's `QueryResult` and an Anthropic
  client; tests inject fake model/search clients.
- `AnswerResult` contains `status` (`answered`, `no_match` or `unsupported`),
  `answer`, guarded `query` or `None`, at most 20 `LogLine` evidence items in
  `lines`, `model`, and `input_tokens`/`output_tokens` totals for both model steps.
- Before search, revalidate the query envelope and file scope through the
  existing guard. Reject a query for another file, an unguarded query or a
  later unsafe mutation. Reapply server-owned limits without modifying the
  caller's `QueryResult`.
- Execute only against the `logs` index with partial search results disabled.
  Reject timed-out responses, failed shards, inexact hit counts, evidence from
  another file, or a changed total between count and evidence searches.
- For nonzero count/aggregation queries with `size: 0`, fetch bounded evidence
  through the same guarded filters, with `size: 20` and ascending `line_no`.
  Do not repeat the aggregation in that evidence lookup. Line queries reuse
  returned hits and retain at most 20 evidence lines.
- The answer-model payload contains the trimmed question, answer type, exact
  matching total, computed aggregations, a sample indicator and bounded
  evidence. It does not contain the whole file. In the prompt only, cap each
  evidence line's `raw` and `message` at 4,000 characters plus ` [truncated]`;
  preserve the original returned `LogLine` values.
- Accept at most two structured sentence entries. Each nonempty sentence must
  cite at least one supplied line number; the app sorts/deduplicates those
  numbers and appends `(lines 12, 40).` itself. Reject fabricated, missing,
  wrongly typed or embedded model-written citations rather than showing an
  unsupported answer.
- An exact zero count returns `answered` and
  `There are 0 matching log lines.`, without evidence citations or an answer-model
  call. Other empty results, a missing `logs` index, refused/incomplete model
  output, malformed structured output or unusable citations return `no_match`
  and `I don't know.`.
- An unsupported query returns `unsupported`, its explanation, no query and no
  search or answer-model call. A whitespace-only question raises
  `ValueError("Question is empty.")` before either service is used.
- Model API/connection failures raise the existing `LLMUnavailableError`.
  Unsafe queries and search failures propagate without a guessed answer.
  Search clients created by this function are closed, including on failure,
  before answer-model generation; injected clients remain caller-owned.

## Requirements

- Preserve the `generate_answer`/`AnswerResult` contract and confirmed exact-zero
  behavior documented in AGENTS.md. Reuse `guard_query`, `QueryResult`,
  `LLMUnavailableError` and `LogLine`; do not create a second query language or
  bypass the file-scope guard.
- Treat logs as untrusted data, keep the model context bounded, and never add
  API keys, datasets, model files or `.env` values to Git.
- Use the existing backend dependencies. Automated tests must run without a
  real OpenSearch instance, dataset, model or API key.
- Existing acceptance tests are in `backend/tests/test_answer_agent.py` in
  the original code PR. The table maps the criteria to those unmodified tests;
  it does not claim that they were named or written after this task file.
- Run `pytest` and `ruff check .` from `backend/`. Tests exercise the real
  answer step with fake service responses, including the SDK parsing path with
  mocked HTTP. No live-model accuracy or cost result is claimed by this task.

| Criterion | Existing test in `test_answer_agent.py` |
|---|---|
| 1 | `test_count_uses_exact_total_and_fetches_bounded_matching_evidence`; `test_line_query_reuses_returned_hits_and_limits_evidence` |
| 2 | `test_aggregation_keeps_computed_results_and_fetches_evidence_without_repeating_aggs` |
| 3 | `test_exact_zero_count_is_answered_without_a_model_or_fabricated_citations` |
| 4 | `test_empty_results_say_dont_know_without_calling_the_model`; `test_missing_index_means_insufficient_evidence_even_for_a_count` |
| 5 | `test_unsupported_query_does_no_search_or_answer_generation` |
| 6 | `test_invalid_or_missing_citations_never_produce_an_answer`; `test_each_sentence_needs_its_own_valid_evidence`; `test_incomplete_or_refused_model_output_does_not_get_used`; `test_malformed_structured_output_is_not_used` |
| 7 | `test_unguarded_or_wrongly_scoped_queries_are_rejected_before_any_io`; `test_guarded_envelope_cannot_hide_a_later_unsafe_mutation`; `test_partial_or_inexact_search_results_never_go_to_the_llm`; `test_evidence_from_a_different_file_never_goes_to_the_model`; `test_changed_results_between_count_and_evidence_are_rejected` |
| 8 | `test_prompt_contains_only_bounded_results_and_the_question`; `test_long_evidence_is_bounded_without_altering_returned_lines` |
| 9 | `test_count_uses_exact_total_and_fetches_bounded_matching_evidence`; `test_exact_zero_count_is_answered_without_a_model_or_fabricated_citations` |
| 10 | `test_empty_question_is_rejected_before_any_io` |
| 11 | `test_llm_api_errors_use_the_existing_unavailable_exception` |
| 12 | `test_search_errors_propagate_and_an_owned_client_is_closed`; `test_owned_search_client_is_closed_before_calling_the_model`; `test_count_uses_exact_total_and_fetches_bounded_matching_evidence` |

## Acceptance criteria

1. Given usable structured model output, a supported nonempty count or line query returns `answered` with real
   evidence-line citations and at most 20 matching evidence lines; a line query
   reuses its returned hits instead of making an extra evidence search.
2. A nonempty aggregation result is passed intact to answer generation, while
   its bounded evidence lookup uses the same filters without repeating the
   aggregation.
3. An exact zero count returns `answered` with `There are 0 matching log lines.`,
   no evidence citations and no answer-model call.
4. Empty line/aggregation results or a missing `logs` index return `no_match`
   with `I don't know.`, without calling the answer model.
5. An unsupported query preserves its explanation and performs no search or
   answer generation.
6. Missing/invalid citations or unusable/refused structured model output return
   `no_match` with `I don't know.` rather than an unsupported generated answer.
7. An unsafe query or incomplete, changed or cross-file search result is rejected
   before it can be used for answer generation.
8. The model receives only the defined bounded payload; evidence `raw`/`message`
   values exceeding 4,000 characters are truncated in the prompt while returned
   evidence retains its original text.
9. Returned token totals include both query-generation usage and any answer-model
   usage; an answered zero retains only the query-step totals.
10. A whitespace-only question raises `ValueError("Question is empty.")` before
    any search or answer-model call.
11. An answer-model API failure raises `LLMUnavailableError` instead of returning
    a fabricated answer.
12. Search errors propagate and function-owned search clients close, including
    on failure; a caller-injected search client is not closed by this function.
