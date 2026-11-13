# AGENTS.md: LogWhisperer guide for AI coding agents and teammates

Read this whole file before writing code. It is the source of truth for structure, contracts and team rules. If an issue and this file disagree, stop and ask the human you're working with.

## The project in one paragraph

LogWhisperer is a web app that reads system logs, spots what went wrong, and answers questions about it in plain English. Users upload a log file, browse and filter it, see unusual activity flagged by a model we train, and ask questions that an LLM turns into OpenSearch queries, with the supporting log lines shown. It is a CSE 115A (UC Santa Cruz) team project run with Scrum: four two-week sprints, one release.

## Where we are now: Sprint 1

**Sprint goal:** upload, browse and filter real logs; set up the project.

| Person | GitHub | Sprint 1 issues, in order |
|---|---|---|
| Stepan (Product Owner) | @stepm01 | #13 working agreements → #17 baseline model spike → #16 LLM query spike |
| Gantamir (Scrum Master) | @Gantaaa | #23 data script → #22 Docker Compose → #12 CI → #31 load-time check → #36 Scrum board (ongoing) |
| Andre | @Andre-831 | #20 backend skeleton → #15 Drain spike → #24 parser → #25 upload endpoint → #26 tests |
| Austin | @austinlien | #14 OpenSearch spike → #27 bulk indexing → #28 paginated endpoint → #32 filters → #33 filter tests |
| Stanley | @stanleys12 | #21 frontend skeleton → #29 upload page → #30 log table → #34 filter bar → #35 count + empty state |

**Issue names** follow one pattern: `Sprint N · Type – Title`.

- **Story N**: a user story (Story 1 = US-1 in slides and older notes), with points at the end
- **Task N.M**: task M of Story N (Task 1.4 belongs to Story 1)
- **Setup N** / **Setup N.M**: project infrastructure (Setup 1.2 is part of Setup 1)
- **Spike N**: time-boxed research

User stories this sprint: **#1** (upload and browse) and **#2** (filter). Later sprints are in the backlog (issues labeled `sprint-2` to `sprint-4`); don't build them yet.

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
    anomaly/           # scoring uploads for unusual blocks: model, grouping, `anomalies` index (#62, Gantamir)
  tests/               # pytest; fixtures in tests/fixtures/
  requirements.txt
frontend/              # Vite + React + TypeScript              (#21, #29, #30, #34, #35, Stanley)
scripts/               # dataset download etc.                  (#23, Gantamir)
eval/                  # verified question-answering evaluation sets and tools (#66, #70)
spikes/<issue>-<name>/ # spike code + a short FINDINGS.md; not production code
training/              # model training code and configs (see training/README.md)
docs/                  # results, decisions
data/                  # git-ignored: raw datasets and samples
models/                # git-ignored: model files such as the anomaly model (see MODEL_PATH)
docker-compose.yml     # (#22, Gantamir)
```

**Own your folders.** Change files outside the areas your issues cover only after agreeing with their owner.

## Tech and versions

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `python-multipart` (uploads), `opensearch-py`, pytest + httpx, ruff.
- **Frontend:** Node 20+, Vite, React, TypeScript (strict), ESLint, the browser `fetch` API.
- **Search:** OpenSearch 2.x, single node, security plugin disabled for local development only.
- **Local ports:** backend `8000`, frontend `5173`, OpenSearch `9200`.
- **Environment variables:** backend `OPENSEARCH_URL` (default `http://localhost:9200`; `http://opensearch:9200` inside Docker Compose), `ANTHROPIC_API_KEY` (secret) and `LLM_MODEL` (default `claude-haiku-5-5`) and `MODEL_PATH` (the anomaly model file, default `models/baseline_lookup.json`; create it with `python training/export_lookup_model.py`); frontend `VITE_API_URL` (default `http://localhost:8000`). Secrets go in `.env` (git-ignored), never in code.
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

### OpenSearch index `anomalies`

One document per `(file_id, block_id)`, written after an upload is scored. Document `_id` is `"{file_id}:{block_id}"`. Mapping:

```json
{
  "mappings": {
    "properties": {
      "file_id":    { "type": "keyword" },
      "block_id":   { "type": "keyword" },
      "score":      { "type": "float" },
      "flagged":    { "type": "boolean" },
      "first_line": { "type": "integer" },
      "last_line":  { "type": "integer" },
      "line_count": { "type": "integer" },
      "model":      { "type": "keyword" }
    }
  }
}
```

`score` is higher for more unusual blocks. `flagged` is the model's own verdict and is not always `score >= some cutoff` (the LSTM flags by rank). `first_line`/`last_line` are the `line_no` of the block's first and last line and `line_count` counts every line that mentions the block. `model` is the name of the model that scored it. A block is every distinct `block_ids` value found in the file; a block with no matched events is stored with `flagged: false`.

### Internal Python interfaces

- `backend/app/parsing`: `parse_line(line: str, line_no: int) -> ParsedLine`
- `backend/app/parsing`: `EventMatcher().match(message: str) -> str | None`;
  `EventMatcher().event_ids` lists the canonical IDs in the spike's lexicographic
  column order for event-count vectors. The parser reuses one compiled matcher.
- `backend/app/search`: `index_lines(file_id: str, lines: list[ParsedLine]) -> int` (returns the number indexed; creates the index with the mapping if missing)
- `backend/app/anomaly`:
  - `AnomalyModel`: `name: str` and `score(sequences: Sequence[Sequence[str]]) -> list[BlockScore]`. It takes the ordered event IDs of many blocks at once and returns one `BlockScore(score, flagged)` per block, so the LSTM (#61) can replace the baseline without changing the API.
  - `get_anomaly_model() -> AnomalyModel` loads the file at `MODEL_PATH` on first use (not at startup) and raises `AnomalyModelUnavailableError` if it is missing or doesn't match the parser's event IDs.
  - `score_blocks(lines: list[ParsedLine], model: AnomalyModel) -> list[BlockResult]` groups lines by `block_ids` and scores each block in one batch.
  - `index_anomalies(file_id: str, blocks: list[BlockResult]) -> int` (returns the number indexed; creates the index with the mapping if missing)
- `backend/app/ask`:
  - `get_file_context(file_id: str) -> FileContext` (line count, first and last timestamp, level counts)
  - `generate_query(question: str, file_id: str, context: FileContext, client: anthropic.Anthropic) -> QueryResult`: `status` is `"ok"` (with a guarded `body` for the `logs` index and an `answer_type` of `count`, `lines` or `aggregation`) or `"unsupported"` (with the reason in `explanation`). Raises `ValueError("Question is empty.")` and `LLMUnavailableError` when the API call fails.
  - `guard_query(raw: dict, file_id: str) -> dict` (the server-side guardrails; raises `UnsafeQueryError`). Every model-written query goes through it before it runs.
- The upload endpoint gets `index_lines`, the block scorer and `index_anomalies` through FastAPI dependencies so tests can swap in fakes; the ask endpoint gets its LLM client from `get_llm_client` the same way. **Tests in CI must not need a running OpenSearch or an API key.**

### HTTP API

All errors use FastAPI's default shape: `{"detail": "Human-readable message."}`. CORS allows `http://localhost:5173`.

**`GET /api/health`** → `200 {"status": "ok"}`

**`POST /api/logs/upload`**: multipart form, field `file` (`.log` or `.txt`, up to 200 MB)

```json
201 { "file_id": "3f2a9c...", "filename": "hdfs_100k.log",
      "lines_total": 100000, "lines_parsed": 99987, "lines_unparsed": 13,
      "blocks_total": 7940, "blocks_flagged": 667 }
```

- `400 {"detail": "File is empty."}`
- `400 {"detail": "Only .log and .txt files are supported."}`
- `413 {"detail": "File is larger than 200 MB."}`
- `500 {"detail": "The anomaly model is not available."}` when the model file at `MODEL_PATH` is missing or unusable. Blocks are scored before anything is indexed, so nothing is written. If storing the results fails after the lines were indexed, the upload returns `500 {"detail": "Internal Server Error"}` and the lines stay indexed.

`file_id` is a new UUID4 hex string per upload. `blocks_total` is the number of distinct blocks in the file and `blocks_flagged` how many the model flagged (see the `anomalies` index).

The baseline model (`lookup-rule-hdfs-v1`) judges whole blocks. Uploads that start or end in the middle of blocks, such as the first 100k lines of the raw HDFS log, get more false flags: on that cut, about 8% of blocks are flagged and roughly a quarter of those are truly anomalous. Use `data/samples/hdfs_demo.log` (whole blocks) to demo anomaly flagging.

**`GET /api/logs`**

| Param | Required | Notes |
|---|---|---|
| `file_id` | yes | from the upload response |
| `page` | no | ≥ 1, default 1 |
| `page_size` | no | 1–200, default 50 |
| `q` | no | full-text search over `message` and `raw` (US-2) |
| `level` | no | repeatable: `level=WARN&level=ERROR` (US-2) |
| `start`, `end` | no | ISO 8601 date-times, inclusive (US-2) |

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

**Frontend tip:** until the backend endpoints are merged, mock these exact responses so the frontend and backend meet in the middle.

## How we work

1. **One issue per branch**, from the latest `main`: `feature/<issue-number>-<short-name>` (spikes: `spike/<issue-number>-<short-name>`).
2. **Small pull requests.** Put `Closes #<n>` in the description and tick the Definition of Done in the PR template.
3. **At least one teammate reviews** before merging. CI must pass.
4. **Never commit** secrets, `.env`, datasets, or model files (`.gitignore` covers the common cases).
5. **Spikes** produce `spikes/<issue>-<name>/FINDINGS.md`: what you tried, what worked, what you recommend. Keep it short.
6. **Move your card on the Scrum board**: Sprint 1 → In Progress (when you start) → In Review (when your PR is open). It moves to Done on its own when the PR merges and closes the issue. Mention blockers at stand-up.

## Rules for AI agents

- Start by reading this file and the assigned issue. **Propose a plan** (files to create or change, how you'll test) and wait for the human's OK before writing code.
- Stay inside the issue's scope and the owner's folders. Don't refactor or "improve" unrelated code.
- Follow the contracts above exactly: names, fields, status codes, error messages. If something is missing or ambiguous, ask; don't invent a new contract.
- Write tests alongside the code. Run `pytest` and `ruff check .` (backend) or `npm run lint && npm run build` (frontend) before saying you're done.
- Prefer simple, readable code with type hints. No new dependencies without saying why.
- Never push to `main` directly, never force-push shared branches, never commit secrets or data.
- When finished, summarize: what changed, how it was tested, anything left for a follow-up issue.

## Useful links

- Backlog and tasks: GitHub issues (`sprint-1` label for this sprint)
- Training workflow: `training/README.md`
- Results: `docs/results.md`
- Why we chose each tool and approach: `docs/decisions.md` (read before proposing a different tool)
- Dataset: [Loghub](https://github.com/logpai/loghub) (HDFS, BGL)
