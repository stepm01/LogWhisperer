---
id: US-4-T-5
story: US-4
sprint: 3
assignee: Stanley Shen
estimate_hours: 3
---

# Score the question box on the evaluation set without the ask endpoint

## Description
Serves US-4 (ask a question in plain English; GitHub #4, task #70). The evaluation runner (`python -m eval.run`) can only reach the question box through `POST /api/ask`, which doesn't exist yet (#69), so the team has no accuracy number. This slice adds a `--direct` mode that answers each evaluation question in-process with the same backend functions the endpoint will call: `get_file_context`, `generate_query` (#67) and `generate_answer` (#68). It needs OpenSearch and an Anthropic API key, but no running backend. With it I record the first accuracy number for the question box in `docs/results.md`, which #70 asks for.

**Timing, stated openly:** this task file was written on 2026-11-18, after Sprint 3 ended (Nov 15), and is submitted late for Sprint 3. Our team adopted the course task workflow this week (#124), and my earlier Sprint 3 pull requests (#96, #119) have no task files.

**Depends on #91:** the runner itself (`eval/run.py`, `eval/scoring.py`) is in PR #91, which isn't merged yet. This branch merges it in, and this PR merges after #91.

Out of scope: the `POST /api/ask` endpoint (#69), the API mode's behavior (unchanged), the scoring rules in `eval/scoring.py`, the combined accuracy report (US-6-T-3, #104), and setting the Story 4 accuracy target (a team decision based on the number this task records).

## Specs
- **Command:** `python -m eval.run --direct [--file-id ID] [--record "what changed" --who @handle]`, run from the repository root.
- **Indexing in `--direct` mode:**
  - Without `--file-id`, the runner first checks the demo sample's SHA-256 against `EXPECTED_SAMPLE_SHA256`, as the API mode does. A different file stops the run with exit code 1 before anything is indexed.
  - It then indexes the sample in-process through the new `index_sample(sample: Path, indexer=index_lines) -> str`. That function parses every line the way `POST /api/logs/upload` does (`parse_line` on each line decoded as UTF-8 with replacement, numbered from 1), indexes all lines under a new UUID4 hex `file_id` through `indexer`, and returns that `file_id`.
  - With `--file-id`, nothing is indexed and that file is used.
  - `--api` isn't used in `--direct` mode.
- **Answering:** the new `direct_asker(file_id, llm_client, *, context_reader=get_file_context, query_writer=generate_query, answerer=generate_answer) -> Asker` returns a function that takes a question and returns the same dictionary shape `evaluate` already reads:
  - `{"status", "answer", "model", "usage": {"input_tokens", "output_tokens"}}`;
  - `status`, `answer` and `model` come from `generate_answer`'s `AnswerResult`;
  - `usage` holds its token counts, which already include the query step.
  - `get_file_context` is called once per run, not once per question.
  - Each question goes through `generate_query(question, file_id, context, llm_client)`, then `generate_answer(question, file_id, query_result, llm_client)`.
- **Cost:** with token counts present, the summary's total cost is known for any model in `PRICES`, including the default `claude-haiku-5-5`.
- **Errors:**
  - Without `ANTHROPIC_API_KEY` in the environment, `--direct` stops with exit code 1 and the message "--direct needs ANTHROPIC_API_KEY (see eval/README.md).". It does this before indexing or asking anything.
  - An exception from any of the three functions (for example `LLMUnavailableError`) marks only that question as an error and the run continues, as in the API mode.
- **Output:** the same printout, details file in `data/processed/eval/` and optional `docs/results.md` row as the API mode.
- **Files touched:**
  - `eval/run.py` (`index_sample`, `direct_asker`, the `--direct` flag);
  - `eval/tests/test_run.py`;
  - `eval/README.md`;
  - `docs/results.md` (the first accuracy row).

## Requirements
- Reuse the backend's own functions from `backend/app` (`parse_line`, `index_lines`, `get_file_context`, `generate_query`, `generate_answer`, `get_llm_client`). Don't copy their logic into `eval/`.
- Don't change their contracts in AGENTS.md or the API mode's behavior.
- No new dependencies.
- Make `backend/` importable from `eval/` the same way `training/hdfs.py` does.
- Tests use fakes for the language model, OpenSearch and the indexer, so they need no API key, network or running service. Existing tests in `eval/tests` keep passing.
- Never commit the API key, the demo sample or the `data/processed/eval/` details files.

## Acceptance criteria
1. `direct_asker` passes each question, the file ID and the file context to `generate_query`, and that result to `generate_answer`. It returns the answer's `status`, `answer` and `model`, with its token counts under `usage`.
2. `direct_asker` reads the file context once, however many questions are asked.
3. `evaluate` with a `direct_asker` scores the answers and reports a known total cost for `claude-haiku-5-5`.
4. When the language model raises `LLMUnavailableError` for one question, that question is an error and the next question is still answered and scored.
5. `index_sample` parses the sample's lines in order, numbered from 1, decoding invalid UTF-8 with replacement. It indexes them under one new 32-character hex `file_id` and returns that ID.
6. `python -m eval.run --direct` without `ANTHROPIC_API_KEY` exits with code 1 and the message "--direct needs ANTHROPIC_API_KEY (see eval/README.md).", without indexing.
7. `python -m eval.run --direct` with a sample that isn't the fixed demo sample exits with code 1 before indexing.
8. `python -m eval.run --direct --file-id ID` asks about that file without indexing anything.
