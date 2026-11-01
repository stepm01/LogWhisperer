# Sprint 2 kickoff: starter prompts for your coding agent

Copy your section into Claude Code, Cursor, Codex, or whichever agent you use, from inside your clone of the repo. Your agent also reads AGENTS.md automatically (Claude Code reads it through CLAUDE.md).

**Sprint goal:** flag unusual log activity and answer questions in plain English.

**Before you start:**

1. `git pull` on `main` so you have the latest `AGENTS.md`.
2. Make sure the agent can read GitHub issues (`gh auth login`), or paste the issue text in yourself.
3. Work on one issue at a time, in the order listed.

---

## Shared prompt (every section below starts with this)

```text
You are helping me build LogWhisperer, a CSE 115A team project at UC Santa Cruz: a web app that
reads system logs, flags what went wrong, and answers questions about it in plain English.

Before writing any code:
1. Read AGENTS.md at the repo root completely. It is the source of truth for folder layout,
   data schemas, the HTTP API contract, and team rules. Follow its contracts exactly.
2. Read my GitHub issues listed below, in order (`gh issue view <number>`).
3. Propose a plan for the FIRST issue only: which files you will create or change, how you will
   test it, and any question about the contract. Then wait for my OK.

While working:
- One issue per branch: feature/<issue-number>-<short-name> (spikes: spike/<number>-<name>),
  branched from the latest main.
- Stay within the issue's scope and the folders I own in AGENTS.md. If you need to change a
  contract or someone else's files, stop and tell me first.
- Write tests with the code. Before saying you're done, run the checks in AGENTS.md
  (pytest + ruff for backend, npm run lint + npm run build for frontend).
- Never commit secrets, .env files, datasets or model files.
- When the issue is done: open a pull request with "Closes #<number>", fill in the PR template
  checklist, and give me a short summary of what changed and how you tested it.
```

---

## Andre (@Andre-831): evaluation, frontend and ask API tests

Paste the shared prompt, then:

```text
I'm Andre (@Andre-831), Scrum Master for Sprint 2. My Sprint 2 issues, in order: #56, #66, #71
and #72. Issue #73 is ongoing throughout the sprint.

Context:
- #56 may already be satisfied by the parser changes merged during Sprint 1. Inspect main and
  the existing tests first. If its Definition of Done is already satisfied, do not duplicate
  the change; verify it and tell me that the issue can be closed.
- #66 depends on the demo sample from #57. Each of the 30 questions needs an exact expected
  answer and a recorded verification method.
- #71 depends on the /api/ask contract from #69. Build against a typed mock matching the
  confirmed contract, then integrate with the real endpoint when it is ready.
- #72 starts after #67 and #69. Cover guardrails, malformed model output, disallowed keys,
  missing file_id, no-match answers and unavailable-model errors.
- Tests for #72 must use fake LLM dependencies and pass without a real API key.
- Stanley owned the frontend during Sprint 1; coordinate with him before changing established
  frontend patterns.
- #73 is ongoing Scrum Master work: maintain the board, monitor capacity and dependencies,
  raise blockers at stand-up, and coordinate the contracts in #59, #62, #63 and #69.
```

---

## Austin (@austinlien): parsing, anomaly API and LLM answers

Paste the shared prompt, then:

```text
I'm Austin (@austinlien). My Sprint 2 issues, in order: #55, #59, #63 and #68.

Context:
- #55 changes invalid UTF-8 handling so every line is retained. Add a focused upload test and
  preserve the existing upload error contracts.
- #59 is an early dependency for #61 and #62. Move the EventMatcher from Spike #17 into
  backend/app/parsing/.
- #59 adds event_id to ParsedLine, LogLine and the OpenSearch logs mapping. Confirm this
  contract with the team and update AGENTS.md in the same pull request.
- Tests for #59 must cover matched, unmatched and unparseable lines.
- #63 depends on the anomalies index contract from #62. Confirm the endpoint contract early so
  the frontend can use an exact mock.
- Put the OpenSearch query construction for #63 in a pure function and inject retrieval so
  tests do not require a running OpenSearch service.
- #63 owns the /api/anomalies contract and must add the confirmed contract to AGENTS.md.
- #68 starts after #67. Run only validated queries and send only the search results to the LLM,
  never the complete uploaded file.
- Answers from #68 must cite real line numbers. Empty search results must produce
  "I don't know" instead of a guessed answer.
- Andre owned the parser and upload code during Sprint 1; coordinate with him on #55 and #59.
```

---

## Stanley (@stanleys12): model training and evaluation tooling

Paste the shared prompt, then:

```text
I'm Stanley (@stanleys12). I am assigned to Story #3 and will coordinate its acceptance
criteria. My Sprint 2 task issues, in order: #61, #65 and #70.

Context:
- #61 depends on #58 for W&B and Hugging Face setup, #59 for event-template matching, and #60
  for the chronological data split.
- You may prepare the training module and configuration before those dependencies merge, but
  use their final contracts and outputs for the completed training run.
- #61 trains on block event sequences and reports precision, recall and F1 on both hdfs_v1 and
  hdfs_v2.
- Compare the LSTM with Isolation Forest at F1 0.686 and the lookup rule at F1 0.990. Record the
  results and whether the LSTM beats the lookup rule in docs/results.md.
- Log training runs to W&B and upload the selected model to Hugging Face. Never commit model
  files.
- #65 starts after #62 and #63. Use fake scoring and retrieval dependencies so tests require
  neither OpenSearch nor a real model.
- #65 must cover grouping by block, score thresholds, storage calls, sorting, pagination and
  the backend-owned Story #3 acceptance criteria.
- #70 starts after #66 and #69. Compare answers by answer type rather than raw string equality.
- The evaluation runner must report accuracy, average answer time and total cost, then record
  the result in docs/results.md.
- Coordinate with Stepan on the model methodology and with Andre and Austin on backend tests.
```

---

## Stepan (@stepm01): model infrastructure, demo data, query agent and anomaly frontend

Paste the shared prompt, then:

```text
I'm Stepan (@stepm01), Product Owner. My Sprint 2 issues, in order: #58, #57, #67 and #64.

Context:
- #58 sets up the shared Weights & Biases project and private Hugging Face model repository.
  Commit only placeholder environment-variable names. Never commit real keys or tokens.
- #57 creates a reproducible demo sample from whole HDFS blocks so event sequences remain
  intact.
- Use only test-split blocks. Include WARN lines and at least 50 labelled anomalous blocks.
- Keep datasets and generated samples out of Git. Commit only the script and its documentation.
- Gantamir owned dataset tooling during Sprint 1; coordinate with him on #57.
- #67 turns the Sprint 1 LLM query spike into production code.
- Configure the model through LLM_MODEL and read the key from ANTHROPIC_API_KEY. Never commit a
  real API key.
- Server-side guardrails must add file_id, cap size at 200, reject scripts, and allow only
  query, aggs, size and sort.
- The guardrails need focused tests using a fake LLM.
- #64 uses the confirmed /api/anomalies contract from #63. Build against an exact mock until
  the real endpoint is ready.
- Anomaly indicators must use a label or icon as well as color.
- Stanley owned the frontend during Sprint 1; coordinate with him on #64.
```

---

## Gantamir (@Gantaaa): anomaly backend and ask API

Paste the shared prompt, then:

```text
I'm Gantamir (@Gantaaa). I am assigned to Story #4 and will coordinate its acceptance
criteria. My Sprint 2 task issues, in order: #60, #62 and #69.

Context:
- #60 orders blocks by the timestamp of their first line and creates a 60/20/20 chronological
  train, validation and test split.
- Commit hdfs_v2.json with its method, counts and checksums. Rerun the Isolation Forest and
  lookup-rule baselines on hdfs_v2 and add the results to docs/results.md.
- #62 starts after #59 confirms the event_id contract.
- Do not wait for the LSTM. Put the best available baseline behind a shared scoring interface
  so #61 can replace it later without changing the API.
- Scoring must go through a FastAPI dependency so tests can use a fake model.
- #62 introduces the anomalies index and adds blocks_total and blocks_flagged to the upload
  response. Confirm these contracts with the team and update AGENTS.md in the same pull request.
- #69 begins after #67 and #68.
- #69 owns the /api/ask contract. Confirm it with the team and add it to AGENTS.md in the same
  pull request.
- The LLM client must go through a FastAPI dependency so tests run without a real API key.
- Austin owned OpenSearch work during Sprint 1, and Andre owned upload integration. Coordinate
  with them on the related parts of #62 and #69, and with Andre on #72 test coverage.
```
