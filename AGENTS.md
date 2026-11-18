# AGENTS.md: LogWhisperer guide for AI coding agents and teammates

Read this whole file before writing code. It is the source of truth for structure, contracts and team rules. If an issue and this file disagree, stop and ask the human you're working with.

## The project in one paragraph

LogWhisperer is a web app that reads system logs, spots what went wrong, and answers questions about it in plain English. Users upload a log file, browse and filter it, see unusual activity flagged by a model we train, and ask questions that an LLM turns into OpenSearch queries, with the supporting log lines shown. It is a CSE 115A (UC Santa Cruz) team project run with Scrum: four two-week sprints, one release.

## Where we are now: Sprint 3

**Sprint goal:** finish anomaly detection and question answering (Stories #3 and
#4), then show errors and anomalies over time (Story #5). Selected evaluation
work from Story #6 is assigned; the remaining scope needs a capacity decision.

The team allocation is recorded in [planning issue #116](https://github.com/stepm01/LogWhisperer/issues/116).
Read [the Sprint 3 kickoff guide](docs/sprint-3-kickoff.md) for dependencies,
review handoffs, current integration status and contract decisions still pending.
Sprint dates remain unset. Estimates are planning allowances, not time spent.

| Person | GitHub | Sprint 3 work, in order |
|---|---|---|
| Austin (Scrum Master) | @austinlien | #63 anomaly API and #68 answer handoff → #99 timeline → #100 range selection; #116 planning and #123 Scrum ongoing |
| Gantamir | @Gantaaa | #62 scoring fixes → #69 ask API → #115 LLM settings → #113 real anomaly UI → #98 anomaly timestamps → #114 evaluation/scripts CI |
| Stanley | @stanleys12 | #61 training handoff → #65 anomaly tests → #70 first evaluation; #87 backend block filtering → #104 combined report |
| Andre | @Andre-831 | #71 ask UI and #72 ask tests; #87 frontend block filtering → #101 timeline tests and speed check |
| Stepan (Product Owner) | @stepm01 | Coordinate PR #91 scoring fixes → #97 histogram API → #102 verified questions 31–65; clarify #103 |

**Issue names** follow one pattern: `Sprint N · Type – Title`.

- **Story N**: a user story (Story 1 = US-1 in slides and older notes), with points at the end
- **Task N.M**: task M of Story N (Task 1.4 belongs to Story 1)
- **Setup N** / **Setup N.M**: project infrastructure (Setup 1.2 is part of Setup 1)
- **Spike N**: time-boxed research

Work only on the confirmed allocation above. **#103** stays pending and unassigned
until the Product Owner clarifies its answer-status examples and capacity is
confirmed. **#105–#112** remain outside the committed allocation, including the
accuracy page, final accuracy run, summaries and model switching. Keep parent
stories open until their acceptance criteria pass. Sprint 1 and Sprint 2 kickoff
guides are historical; use this guide and #116 for current assignments.

## Repository layout

```
backend/
  app/
    main.py            # FastAPI app, CORS, routers           (#20, Andre)
    models.py          # ParsedLine, LogLine (schemas below)   (#20, Andre)
    api/upload.py      # POST /api/logs/upload                 (#25, Andre)
    api/logs.py        # GET  /api/logs                        (#28, #32, Austin)
    parsing/           # HDFS fields (#24, Andre), event matching (#59, Austin)
    search/            # OpenSearch client, mapping, indexing, query builder (#27, #32, Austin)
    ask/               # questions: LLM query agent, guardrails, file context (#67, Stepan)
  tests/               # pytest; fixtures in tests/fixtures/
  requirements.txt
frontend/              # Vite + React + TypeScript              (#21, #29, #30, #34, #35, Stanley)
scripts/               # dataset download etc.                  (#23, Gantamir)
eval/                  # verified question-answering evaluation sets and tools (#66, #70)
spikes/<issue>-<name>/ # spike code + a short FINDINGS.md; not production code
training/              # model training code and configs (see training/README.md)
docs/                  # results, decisions
data/                  # git-ignored: raw datasets and samples
docker-compose.yml     # (#22, Gantamir)
```

**Own your folders.** Sprint 3 includes the agreed rotations listed above and in
#116. Change files outside the areas your issues cover only after agreeing with
their owner. Coordinate shared edits to `frontend/src/api.ts`, `LogsPage`, router
registration and `docs/results.md` before implementation.

## Tech and versions

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `python-multipart` (uploads), `opensearch-py`, pytest + httpx, ruff.
- **Frontend:** Node 20+, Vite, React, TypeScript (strict), ESLint, the browser `fetch` API.
- **Search:** OpenSearch 2.x, single node, security plugin disabled for local development only.
- **Local ports:** backend `8000`, frontend `5173`, OpenSearch `9200`.
- **Environment variables:** backend `OPENSEARCH_URL` (default `http://localhost:9200`; `http://opensearch:9200` inside Docker Compose), `ANTHROPIC_API_KEY` (secret) and `LLM_MODEL` (default `claude-haiku-5-5`); frontend `VITE_API_URL` (default `http://localhost:8000`). Secrets go in `.env` (git-ignored), never in code.
- **Data:** the sample everyone tests on is `data/samples/hdfs_100k.log`, created by `scripts/download_hdfs.py` (#23).

## Contracts (do not change without team agreement)

If you need to change anything in this section, update this file in the same pull request and tell the team.

### HDFS line format

```
081109 203615 148 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_38865049064139660 terminating
yyMMdd HHmmss pid LEVEL component: message
```

`081109 203615` → `2008-11-09T20:36:15` (treat as UTC). Block IDs match `blk_-?\d+`.

### ParsedLine (parser output) and LogLine (stored and returned)

```python
# backend/app/models.py
from datetime import datetime
from pydantic import BaseModel

class ParsedLine(BaseModel):
    line_no: int                    # 1-based position in the uploaded file
    timestamp: datetime | None      # None if the line didn't parse
    pid: int | None
    level: str | None               # uppercase: INFO, WARN, ERROR, ...
    component: str | None           # e.g. "dfs.DataNode$PacketResponder"
    message: str | None
    raw: str                        # the original line, always kept
    parsed: bool                    # False -> only line_no and raw are meaningful
    block_ids: list[str] = []
    event_id: str | None = None     # Loghub E1–E29; None if unparsed or unmatched

class LogLine(ParsedLine):
    file_id: str
```

`event_id` is assigned by matching the parsed message against the 29 canonical
Loghub HDFS_v1 templates. An unmatched message can still have `parsed: true`;
its other fields remain valid. Existing documents without `event_id` are read
as `None`. Raw text, block IDs and line numbering are preserved.

### OpenSearch index `logs`

Document `_id` is `"{file_id}:{line_no}"`. Mapping:

```json
{
  "mappings": {
    "properties": {
      "file_id":   { "type": "keyword" },
      "line_no":   { "type": "integer" },
      "timestamp": { "type": "date" },
      "pid":       { "type": "integer" },
      "level":     { "type": "keyword" },
      "component": { "type": "keyword" },
      "message":   { "type": "text" },
      "raw":       { "type": "text" },
      "parsed":    { "type": "boolean" },
      "block_ids": { "type": "keyword" },
      "event_id":  { "type": "keyword" }
    }
  }
}
```

Before bulk indexing into an existing Sprint 1 index, the indexer explicitly
adds the `event_id` keyword mapping. This does not backfill older documents;
re-upload a file to assign event IDs to its lines.

### Internal Python interfaces

- `backend/app/parsing`: `parse_line(line: str, line_no: int) -> ParsedLine`
- `backend/app/parsing`: `EventMatcher().match(message: str) -> str | None`;
  `EventMatcher().event_ids` lists the canonical IDs in the spike's lexicographic
  column order for event-count vectors. The parser reuses one compiled matcher.
- `backend/app/search`: `index_lines(file_id: str, lines: list[ParsedLine]) -> int` (returns the number indexed; creates the index with the mapping if missing)
- `backend/app/ask`:
  - `get_file_context(file_id: str) -> FileContext` (line count, first and last timestamp, level counts)
  - `generate_query(question: str, file_id: str, context: FileContext, client: anthropic.Anthropic) -> QueryResult`: `status` is `"ok"` (with a guarded `body` for the `logs` index and an `answer_type` of `count`, `lines` or `aggregation`) or `"unsupported"` (with the reason in `explanation`). Raises `ValueError("Question is empty.")` and `LLMUnavailableError` when the API call fails.
  - `guard_query(raw: dict, file_id: str) -> dict` (the server-side guardrails; raises `UnsafeQueryError`). Every model-written query goes through it before it runs.
- The upload endpoint gets `index_lines` through a FastAPI dependency so tests can swap in a fake; the ask endpoint gets its LLM client from `get_llm_client` the same way. **Tests in CI must not need a running OpenSearch or an API key.**

### HTTP API

All errors use FastAPI's default shape: `{"detail": "Human-readable message."}`. CORS allows `http://localhost:5173`.

**`GET /api/health`** → `200 {"status": "ok"}`

**`POST /api/logs/upload`**: multipart form, field `file` (`.log` or `.txt`, up to 200 MB)

```json
201 { "file_id": "3f2a9c...", "filename": "hdfs_100k.log",
      "lines_total": 100000, "lines_parsed": 99987, "lines_unparsed": 13 }
```

- `400 {"detail": "File is empty."}`
- `400 {"detail": "Only .log and .txt files are supported."}`
- `413 {"detail": "File is larger than 200 MB."}`

`file_id` is a new UUID4 hex string per upload.

**`GET /api/logs`**

| Param | Required | Notes |
|---|---|---|
| `file_id` | yes | from the upload response |
| `page` | no | ≥ 1, default 1 |
| `page_size` | no | 1–200, default 50 |
| `q` | no | full-text search over `message` and `raw` (US-2) |
| `level` | no | repeatable: `level=WARN&level=ERROR` (US-2) |
| `start`, `end` | no | ISO 8601 date-times, inclusive (US-2) |
| `block_id` | no | repeatable, up to 200: lines whose `block_ids` include any of them (#87) |

Filters combine with AND. Results are sorted by `line_no` ascending. An unknown `file_id` returns `total: 0`.

```json
200 { "total": 1234, "page": 1, "page_size": 50,
      "items": [ { "file_id": "3f2a9c...", "line_no": 1, "timestamp": "2008-11-09T20:35:18",
                   "pid": 143, "level": "INFO", "component": "dfs.DataNode$DataXceiver",
                   "message": "Receiving block blk_-1608999687919862906 src: ...",
                   "raw": "081109 203518 143 INFO dfs.DataNode$DataXceiver: Receiving block ...",
                   "parsed": true, "block_ids": ["blk_-1608999687919862906"],
                   "event_id": "E5" } ] }
```

- `400 {"detail": "start must be an ISO 8601 date-time."}` (same for `end`)
- `400 {"detail": "At most 200 block IDs are allowed."}`
- `400 {"detail": "block_id must look like blk_123."}` (each value must match `blk_-?\d+`)

**Frontend tip:** until the backend endpoints are merged, mock these exact responses so the frontend and backend meet in the middle.

## How we work

1. **One issue per branch**, from the latest `main`: `feature/<issue-number>-<short-name>` (spikes: `spike/<issue-number>-<short-name>`).
2. **Small pull requests.** Put `Closes #<n>` in the description and tick the Definition of Done in the PR template.
3. **At least one teammate reviews** before merging. CI must pass.
4. **Never commit** secrets, `.env`, datasets, or model files (`.gitignore` covers the common cases).
5. **Spikes** produce `spikes/<issue>-<name>/FINDINGS.md`: what you tried, what worked, what you recommend. Keep it short.
6. **Move your card on the Scrum board**: Sprint 3 → In progress (when you start) → In review (when your PR is ready for teammate review). It moves to Done when the PR merges and closes the issue. Keep draft work In progress and mention blockers at stand-up.

## Rules for AI agents

- Start by reading this file and the assigned issue. **Propose a plan** (files to create or change, how you'll test) and wait for the human's OK before writing code.
- Stay inside the issue's scope and the owner's folders. Don't refactor or "improve" unrelated code.
- Follow the contracts above exactly: names, fields, status codes, error messages. If something is missing or ambiguous, ask; don't invent a new contract.
- Write tests alongside the code. Run `pytest` and `ruff check .` (backend) or `npm run lint && npm run build` (frontend) before saying you're done.
- Prefer simple, readable code with type hints. No new dependencies without saying why.
- Never push to `main` directly, never force-push shared branches, never commit secrets or data.
- When finished, summarize: what changed, how it was tested, anything left for a follow-up issue.

## Useful links

- Backlog and tasks: GitHub issues (`sprint-3` label and Sprint 3 milestone for committed work; #116 records deferred scope)
- Current kickoff and handoffs: [docs/sprint-3-kickoff.md](docs/sprint-3-kickoff.md)
- Sprint 3 stand-ups and burnup: [docs/sprint-3-scrum.md](docs/sprint-3-scrum.md)
- Earlier-sprint materials audit: [docs/sprint-3-preparation.md](docs/sprint-3-preparation.md)
- Training workflow: `training/README.md`
- Results: `docs/results.md`
- Why we chose each tool and approach: `docs/decisions.md` (read before proposing a different tool)
- Dataset: [Loghub](https://github.com/logpai/loghub) (HDFS, BGL)
