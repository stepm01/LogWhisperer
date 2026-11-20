---
id: US-4-T-8
story: US-4
sprint: 4
assignee: Stepan Muradkhanyan
estimate_hours: 3
---

# Answer from totals and aggregations with real supporting lines

## Description
Serves US-4 (ask a question in plain English; GitHub #4, task #161). The first live run of the 30-question evaluation (2026-11-19, `claude-haiku-5-5`) scored 19/30. Every generated query was correct; the misses came after the search:

- For count and aggregation queries, the answer model only sees the first 20 matching lines. The line that shows the answer (the latest timestamp, the top block) is usually not among them, so the model cites nothing and `generate_answer` rejects the answer as "I don't know."
- The model isn't told how the search was sorted, so for "the last WARN line" (newest first, size 1) it hedges that the line may not be the last, or writes line numbers into its text, which is rejected.
- The evaluation scorer reads every number after the first in "(lines 7492, 8790, …)" as part of a list answer, so a correct PID list was marked wrong.

This slice gives the answer model lines that actually show aggregation results, tells it how the search was built, asks for direct answers, and fixes the scorer. The question box and `POST /api/ask` keep their shape.

Out of scope: changing the query agent or its prompt, the guardrails, the frontend, nested aggregations, and setting the accuracy target (a team decision).

## Specs
- **Supporting evidence** (`backend/app/ask/answer_agent.py`, used by `generate_answer`). For a query with `size: 0` and a nonzero total:
  - Each top-level `max` or `min` aggregation with a value adds the matching line that holds it: the same query sorted by that field (`desc` for `max`, `asc` for `min`), then `line_no` ascending, size 1.
  - Each top-level `terms` aggregation adds one example line per returned bucket (the matching line with the lowest `line_no` in that bucket), fetched in one search that repeats the same `terms` aggregation with a `top_hits` sub-aggregation.
  - Supporting lines come first, without duplicates, followed by the first matching lines in `line_no` order; at most 20 lines in total.
  - Every supporting search uses the same file-scoped query and the same complete-results checks; a line from another file is still an error.
  - Queries with `size` above 0 keep using their own returned hits.
- **Answer model input.** Besides the existing fields, the payload has:
  - `search`: the guarded query's `size`, `sort` and `aggs` (`null` when absent);
  - `aggregation_examples`: one entry per supporting line, `{"aggregation": <name>, "value": <max/min value or bucket key>, "line_no": <n>}`.
- **Answer model instructions.** Answer the question directly in one or two sentences; use the search's sort and size to tell what returned lines are (for example, the latest matching line); cite the lines in `aggregation_examples` for facts from aggregations; write UTC timestamps as `2008-11-11 11:13:45 UTC`; don't mention searches, samples, evidence or aggregations, and never put line numbers in the text.
- **Unchanged checks.** Every sentence must cite at least one supplied line, and only supplied lines; inline line numbers are still rejected; zero counts, unsupported queries, missing indices and model failures behave as before.
- **Scorer** (`eval/scoring.py`). The citation pattern removes the whole of "lines 7492, 8790, 13081 and 33936" (and "lines 1,061") before list, count and yes/no answers are read.
- **Evaluation.** After the change, `python -m eval.run --direct --record ...` is run on `eval/questions_v1.jsonl` and its row is kept in `docs/results.md`.

## Requirements
- The `POST /api/ask` response shape, status codes and error messages don't change.
- Answers still never cite a line that wasn't supplied, and the app still appends the citations.
- The 20-line evidence limit and the 4,000-character prompt truncation stay.
- The `generate_answer` description in AGENTS.md is updated in the same pull request to describe the supporting evidence and the extra model input.
- Tests use fake search and LLM clients: no OpenSearch or API key in CI. No new dependencies.
- The answer step's owner (#68) and the evaluation owners are told about the change before review.

## Acceptance criteria
1. For a `size: 0` query with a top-level `max` or `min` aggregation, the evidence starts with the line holding that value, found by sorting the same query on that field, and an answer citing that line is accepted.
2. For a `size: 0` query with a top-level `terms` aggregation, the evidence includes one example line per bucket from a single extra search, and an answer citing a bucket's example line is accepted.
3. Supporting lines and first matching lines are combined without duplicates, at most 20 in total; a supporting line from another file raises an error before the model is called.
4. The answer model's input includes `search` (size, sort, aggs) and `aggregation_examples`, and its instructions ask for direct answers without line numbers in the text.
5. An answer sentence without a valid citation is still rejected with "I don't know.", and count and line queries without aggregations make the same searches as before.
6. The scorer removes multi-number citations, so the answer "PIDs 26, 27, 28, 31, 33, 34, and 35 (lines 7492, 8790, 13081, 33936, 56040, 61412, 94735)." is correct for q018.
