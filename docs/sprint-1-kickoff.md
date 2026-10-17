# Sprint 1 kickoff: starter prompts for your coding agent

Copy your section into Claude Code, Cursor, Codex, or whichever agent you use, from inside your clone of the repo. Your agent also reads `AGENTS.md` automatically (Claude Code reads it through `CLAUDE.md`).

**Sprint goal:** upload, browse and filter real logs; set up the project.

**Before you start:**

1. `git pull` on `main` so you have `AGENTS.md`.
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

## Andre (@Andre-831): backend skeleton and parsing

Paste the shared prompt, then:

```text
I'm Andre (@Andre-831). My Sprint 1 issues, in order: #20, #15, #24, #25, #26.

Context:
- #20 is the foundation others build on: create backend/app/main.py (with CORS for
  http://localhost:5173 and GET /api/health) and backend/app/models.py with ParsedLine and
  LogLine exactly as in AGENTS.md. Keep it small so it can be merged fast; Austin depends on models.py.
- #15 is a time-boxed spike (4 hours): try the drain3 log parser on data/samples/hdfs_100k.log,
  put code and FINDINGS.md in spikes/15-drain/. Record the number of templates and any problems.
  It informs the parser but #24 itself only needs the regex-based HDFS parser.
- #25 must call index_lines through a FastAPI dependency so #26 can test without OpenSearch.
- Austin owns backend/app/search and backend/app/api/logs.py; coordinate before touching them.
```

## Austin (@austinlien): OpenSearch and the logs endpoint

Paste the shared prompt, then:

```text
I'm Austin (@austinlien). My Sprint 1 issues, in order: #14, #27, #28, #32, #33.

Context:
- #14 is a time-boxed spike (4 hours): run OpenSearch locally (Docker), index a few thousand
  lines from data/samples/hdfs_100k.log, and try a keyword search, a level filter, a time-range
  filter, and an errors-per-minute aggregation. Code and FINDINGS.md go in spikes/14-opensearch/.
- #27 and #28 depend on ParsedLine/LogLine in backend/app/models.py from Andre's #20. If it isn't
  merged yet, branch from his PR or copy the exact schema from AGENTS.md.
- Put the OpenSearch query building for #32 in a pure function (params in, query dict out) so
  #33 can test it without a running OpenSearch.
- Andre owns backend/app/parsing and backend/app/api/upload.py; coordinate before touching them.
```

## Stanley (@stanleys12): frontend

Paste the shared prompt, then:

```text
I'm Stanley (@stanleys12). My Sprint 1 issues, in order: #21, #29, #30, #34, #35.

Context:
- Everything I build lives in frontend/ (Vite + React + TypeScript strict).
- The backend may not be ready when I start. Create a small typed API client (e.g.
  frontend/src/api.ts) whose types match the AGENTS.md API contract exactly, and use mock
  responses with the same shape until the real endpoints are merged. Make switching to the
  real API a one-line change.
- Read VITE_API_URL for the backend URL (default http://localhost:8000).
- Every input needs a visible label; handle loading, error and empty states.
- Keep the UI simple and clean; no large UI framework without asking me first.
```

## Gantamir (@Gantaaa): setup, CI, and Scrum Master

Paste the shared prompt, then:

```text
I'm Gantamir (@Gantaaa), Scrum Master for Sprint 1. My issues, in order: #23, #22, #12, #31,
and #36 (ongoing all sprint).

Context:
- #23 first: everyone needs data/samples/hdfs_100k.log. The HDFS dataset is listed on Loghub
  (https://github.com/logpai/loghub); find the official download link there and document the
  source in scripts/README.md. data/ is git-ignored.
- #22: docker-compose.yml with backend (8000), frontend (5173) and OpenSearch (9200, single node,
  security plugin disabled for local dev only). Backend gets OPENSEARCH_URL=http://opensearch:9200.
  The backend and frontend skeletons come from #20 and #21; if they aren't merged yet, use their
  branches to test.
- #12: GitHub Actions on every pull request: backend (pip install, ruff check, pytest) and
  frontend (npm ci, npm run lint, npm run build). Tests must not need OpenSearch.
- #31: time the 100k-line upload with Docker Compose running and post the result on issue #1.
- #36 is process, not code. You can ask me to help draft stand-up notes or a burnup chart sheet.
```

## Stepan (@stepm01): Product Owner and ML spikes

Paste the shared prompt, then:

```text
I'm Stepan (@stepm01), Product Owner. My Sprint 1 issues, in order: #13, #17, #16.

Context:
- #13 is a document, not code: help me turn the team's decisions into docs/working-agreements.md
  (meeting times, communication channel, branch and PR rules, code style, AI tool use, penalty
  for missing stand-up, Definition of Done for tasks and stories).
- #17 spike (6 hours) in spikes/17-baseline-model/: a notebook that loads labeled HDFS data,
  groups events by block ID, builds event-count vectors, trains an Isolation Forest, and reports
  precision, recall and F1 on a held-out split. Follow training/README.md (fixed split, seed).
- #16 spike (4 hours) in spikes/16-llm-query/: try 5 test questions where an LLM turns plain
  English into an OpenSearch query for the `logs` index in AGENTS.md. Note which worked and which
  failed, and the cost per question. Read the API key from .env; never commit it.
- US-1 and US-2 come first if the team needs help; my spikes prepare Sprint 2.
```
