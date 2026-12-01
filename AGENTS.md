# AGENTS.md: LogWhisperer guide for AI coding agents and teammates

Read this whole file before writing code. It is the source of truth for structure, contracts and team rules. If an issue and this file disagree, stop and ask the human you're working with.

## The project in one paragraph

LogWhisperer is a web app that reads system logs, spots what went wrong, and answers questions about it in plain English. Users upload a log file, browse and filter it, see unusual activity flagged by a model we train, and ask questions that an LLM turns into OpenSearch queries, with the supporting log lines shown. It is a CSE 115A (UC Santa Cruz) team project run with Scrum: four two-week sprints, one release.

## Where we are now: Sprint 4

**Sprint goal:** ship the release (#155) with BGL logs working end to end
(Story #8) and the Sprint 3 carry-over finished (Stories #5, #6 and #7).

**Where that stands on 2026-11-30:** Stories #5, #6, #7 and #8 were accepted on
2026-11-29, and Story #10 (our fine-tuned model) on 2026-11-30. The release
slipped from Sunday 2026-11-29 to **Tuesday 2026-12-01**
([docs/release-plan.md](docs/release-plan.md)); v1.0 is not published yet.
**Story #9 (custom charts) is the only story still open**, with #147 and #148
merged and **#149 (keep chart choices while using the app, Austin)** the one
remaining task. The Sprint 4 planning (#137) and Scrum (#138) issues close
after the sprint review and retrospective on Tuesday 2026-12-01. Nothing is
left to cut.

Stanley is Scrum Master. Planning and decisions are in
[#137](https://github.com/stepm01/LogWhisperer/issues/137). Read
[the Sprint 4 kickoff guide](docs/sprint-4-kickoff.md) for starter prompts, who
waits on whom and what each person can start without waiting, and
[the Scrum notes](docs/sprint-4-scrum.md)
for stand-ups and the burnup. Estimates are planning allowances, not time spent.

| Person | GitHub | Sprint 4 work, in order |
|---|---|---|
| Gantamir | @Gantaaa | all done: #143, #139, #115, #114, #145, #152, and #147 from Story 9 |
| Austin | @austinlien | done: #99, #100, #142, #153, #155. **Left: #149** (Story 9) |
| Andre | @Andre-831 | all done: #140, #141, #126, #109, #101 |
| Stanley (Scrum Master) | @stanleys12 | done: #150, #146, #154. **Left: #137 and #138**, which close after the review and retrospective |
| Stepan (Product Owner) | @stepm01 | all done: #105, #144, #151, and #148 from Story 9 |

**Issue names** follow one pattern: `Sprint N · Type – Title`.

- **Story N**: a user story (Story 1 = US-1 in slides and older notes), with points at the end
- **Task N.M**: task M of Story N (Task 1.4 belongs to Story 1)
- **Setup N** / **Setup N.M**: project infrastructure (Setup 1.2 is part of Setup 1)
- **Spike N**: time-boxed research

Work only on the allocation above. Story #9 (#147–#149) was unowned at planning
and has owners now: #147 Gantamir, #148 Stepan, #149 Austin. #111 and #112 are
outside Sprint 4. Don't wait on a teammate's merge: build against the agreed
contract with a mock, a fake or Loghub's `BGL_2k` sample, as the plan describes. Keep parent stories open until their
acceptance criteria pass. Earlier sprints' kickoff guides are historical; use
this guide and #137 for current assignments.

## Repository layout

```
backend/
  app/
    main.py            # FastAPI app, CORS, routers           (#20, Andre)
    models.py          # ParsedLine, LogLine (schemas below)   (#20, Andre)
    api/upload.py      # POST /api/logs/upload                 (#25, Andre)
    api/logs.py        # GET  /api/logs                        (#28, #32, Austin)
    api/ask.py         # POST /api/ask                         (#69, Gantamir)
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

**Own your folders.** Sprint 3 includes the agreed rotations listed above and in
#116. Change files outside the areas your issues cover only after agreeing with
their owner. Coordinate shared edits to `frontend/src/api.ts`, `LogsPage`, router
registration and `docs/results.md` before implementation.

## Tech and versions

- **Backend:** Python 3.11+, FastAPI, Uvicorn, Pydantic v2, `python-multipart` (uploads), `opensearch-py`, pytest + httpx, ruff.
- **Frontend:** Node 20+, Vite, React, TypeScript (strict), ESLint, the browser `fetch` API.
- **Search:** OpenSearch 2.x, single node, security plugin disabled for local development only.
- **Local ports:** backend `8000`, frontend `5173`, OpenSearch `9200`.
- **Environment variables:** backend `OPENSEARCH_URL` (default `http://localhost:9200`; `http://opensearch:9200` inside Docker Compose), `ANTHROPIC_API_KEY` (secret) and `LLM_MODEL` (default `claude-haiku-5-5`) and `MODEL_PATH` (the HDFS anomaly model file, default `models/baseline_lookup.json`; create it with `python training/export_lookup_model.py`) and `BGL_MODEL_PATH` (the BGL anomaly model file, default `models/bgl_lookup.json`; create it with `python training/export_bgl_lookup_model.py`) and `ACCURACY_REPORT_PATH` (the accuracy report, default `eval/results/latest_report.json`) and `QUERY_MODEL_URL` (our fine-tuned query model's OpenAI-compatible server, default `http://localhost:8001`; `http://host.docker.internal:8001` inside Docker Compose) and `QUERY_MODEL_NAME` (default `query-lora-qwen25-coder-1p5b-v1`); frontend `VITE_API_URL` (default `http://localhost:8000`) and `VITE_ASK_MODEL_SELECTION` (`true` shows the query model selector; Compose sets it). Secrets go in `.env` (git-ignored), never in code.
- **Data:** the sample everyone tests on is `data/samples/hdfs_100k.log`, created by `scripts/download_hdfs.py` (#23).

## Contracts (do not change without team agreement)

If you need to change anything in this section, update this file in the same pull request and tell the team.

### HDFS line format

```
081109 203615 148 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_38865049064139660 terminating
yyMMdd HHmmss pid LEVEL component: message
```

`081109 203615` → `2008-11-09T20:36:15` (treat as UTC). Block IDs match `blk_-?\d+`.

### BGL line format

```
1117838570 2005.06.03 R02-M1-N0-C:J12-U11 2005-06-03-15.42.50.675872 R02-M1-N0-C:J12-U11 RAS KERNEL INFO instruction cache parity error corrected
epoch date node time node-repeat type component level message
```

The full `time` field is UTC and keeps its microseconds; `pid` is `None`.
Supported levels are `INFO`, `WARNING`, `SEVERE`, `ERROR`, `FATAL` and
`FAILURE`. Loghub input may have one label token (such as `-` or `APPREAD`)
before `epoch`; it is ignored for parsing and model input but remains in `raw`.

A BGL scored unit contains every parsed line in one upload with the same first
`node` field, in `line_no` order. Its ID is `bgl_node_<node>`, for example
`bgl_node_R02-M1-N0-C:J12-U11`, and the parser stores it in `block_ids`.
HDFS keeps only `blk_-?\d+` values there. An accepted unit ID matches either
`blk_-?\d+` or `bgl_node_[A-Z0-9][A-Z0-9:_-]{0,63}`.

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
    event_id: str | None = None     # HDFS E1–E29 / BGL B1–B120; None if unparsed or unmatched

class LogLine(ParsedLine):
    file_id: str
```

For HDFS, `event_id` is assigned by matching the parsed message against the 29
canonical Loghub HDFS_v1 templates (E1–E29). For BGL (#142), the parser matches
the message against Loghub's 120 canonical BGL templates and maps source
`E<n>` to `B<n>` (B1–B120), so IDs never collide with HDFS. Canonical `<*>`
wildcards cover variable numeric, hex, node, IP and path values while fixed
literal text remains significant. Both parsers reuse compiled matchers and
match only the parsed message, independent of any Loghub label. An unmatched
message can still have `parsed: true` with `event_id: None`; its other fields
remain valid. Existing documents without `event_id` are read as `None`. Raw
text, unit IDs and line numbering are preserved. Re-upload old BGL files to
assign their event IDs; there is no backfill or index mapping change.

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
      "model":      { "type": "keyword" },
      "first_timestamp": { "type": "date" },
      "last_timestamp":  { "type": "date" }
    }
  }
}
```

`score` is higher for more unusual blocks. `flagged` is the model's own verdict and is not always `score >= some cutoff` (the LSTM flags by rank). `first_line`/`last_line` are the `line_no` of the block's first and last line and `line_count` counts every line that mentions the block. `model` is the name of the model that scored it. `first_timestamp`/`last_timestamp` are the `timestamp` of the block's lowest and highest `line_no` that has one (unparsed lines are skipped), in the same format as a log line's `timestamp`; they are left out when no line of the block has a time. Blocks stored before they existed have no such fields (re-upload the file to add them). A block is every distinct `block_ids` value found in the file; a block with no matched events is stored with `flagged: false`.

### OpenSearch index `summaries`

One cached checked root-cause summary per `(file_id, block_id, model)`. Document
`_id` is `"{file_id}:{block_id}:{model}"`. Mapping:

```json
{
  "mappings": {
    "properties": {
      "file_id": { "type": "keyword" },
      "block_id": { "type": "keyword" },
      "model": { "type": "keyword" },
      "status": { "type": "keyword" },
      "sentences": {
        "type": "object",
        "properties": {
          "text": { "type": "text" },
          "line_nos": { "type": "integer" }
        }
      }
    }
  }
}
```

Both `summarized` and `insufficient_evidence` results are cached. The latter has
an empty `sentences` list. A different configured model uses a different cache
document. A missing index or document is a cache miss, not an error.

### Internal Python interfaces

- `backend/app/parsing`: `parse_line(line: str, line_no: int) -> ParsedLine`
  remains the HDFS parser.
- `backend/app/parsing`: `parse_bgl_line(line: str, line_no: int) -> ParsedLine`
  parses BGL fields and stores its `bgl_node_...` unit ID.
- `backend/app/parsing`: `detect_format(lines: Sequence[str]) -> "hdfs" |
  "bgl" | "unknown"` probes at most the first 20 nonblank physical lines. The
  format with more successful parses wins; a tie or no match is `unknown`.
  Upload selects the resulting parser once and uses it for every line.
- `backend/app/parsing`: `EventMatcher().match(message: str) -> str | None`;
  `EventMatcher().event_ids` lists the canonical IDs in the spike's lexicographic
  column order for event-count vectors. The parser reuses one compiled matcher.
- `backend/app/parsing`: `BglEventMatcher().match(message: str) -> str | None`
  matches canonical BGL messages to B1–B120. `BglEventMatcher().event_ids`
  supplies the complete BGL event-vector column order, lexicographically sorted
  (`B1`, `B10`, `B100`, ...), for #144/#145. The BGL parser reuses one compiled
  matcher; model consumers must use this BGL namespace/order rather than HDFS's.
- `backend/app/search`: `index_lines(file_id: str, lines: list[ParsedLine]) -> int` (returns the number indexed; creates the index with the mapping if missing)
- `backend/app/anomaly`:
  - `AnomalyModel`: `name: str` and `score(sequences: Sequence[Sequence[str]]) -> list[BlockScore]`. It takes the ordered event IDs of many blocks at once and returns one `BlockScore(score, flagged)` per block, so the LSTM (#61) can replace the baseline without changing the API.
  - `get_anomaly_model(log_format: str = "hdfs") -> AnomalyModel` loads the model for a file format on first use (not at startup): the file at `BGL_MODEL_PATH` for `"bgl"` (expecting `BglEventMatcher().event_ids`), otherwise the file at `MODEL_PATH` (expecting the HDFS IDs). It raises `AnomalyModelUnavailableError` if the file is missing or doesn't match that parser's event IDs. A relative path is read from the repo root. The upload picks the model from the detected `format`, and the block scorer it uses is called as `scorer(log_format, lines)`.
  - `score_blocks(lines: list[ParsedLine], model: AnomalyModel) -> list[BlockResult]` groups lines by `block_ids` and scores each block in one batch.
  - `index_anomalies(file_id: str, blocks: list[BlockResult]) -> int` (returns the number indexed; creates the index with the mapping if missing, or adds the two time fields to an index made without them). `BlockResult` also carries `first_timestamp` and `last_timestamp` (`datetime | None`).
- `backend/app/search/anomalies`: `build_anomalies_query(file_id: str, flagged_only: bool = True) -> dict` is pure; `read_anomalies(file_id: str, page: int, page_size: int, flagged_only: bool = True) -> tuple[int, str, list[dict]]` returns the exact matching count, model name and stored block items from the `anomalies` index defined in #62. Retrieval owns and closes its client and never loads a scoring model.
- `backend/app/search/summaries`:
  - `read_summary(client: OpenSearch, file_id: str, block_id: str, model: str) -> SummaryResult | None` reads and validates one cached checked result. A missing index/document returns `None`.
  - `store_summary(client: OpenSearch, file_id: str, block_id: str, result: SummaryResult) -> None` creates the mapping if needed and stores the result with `refresh="wait_for"`.
- `backend/app/ask`:
  - `get_file_context(file_id: str) -> FileContext` (line count, first and last timestamp, level counts)
  - `generate_query(question: str, file_id: str, context: FileContext, client: anthropic.Anthropic) -> QueryResult`: `status` is `"ok"` (with a guarded `body` for the `logs` index and an `answer_type` of `count`, `lines` or `aggregation`) or `"unsupported"` (with the reason in `explanation`). Raises `ValueError("Question is empty.")` and `LLMUnavailableError` when the API call fails.
  - `guard_query(raw: dict, file_id: str) -> dict` (the server-side guardrails; raises `UnsafeQueryError`). Every model-written query goes through it before it runs.
  - `check_generated(generated: GeneratedQuery, file_id: str, *, model: str, input_tokens: int = 0, output_tokens: int = 0) -> QueryResult` applies those checks to a proposed query, whichever model wrote it.
  - `generate_query_with_our_model(question: str, file_id: str, context: FileContext, client: OurModelClient) -> QueryResult` (US-10-T-3): our fine-tuned model writes the query from the same `SYSTEM_PROMPT` and `user_message(question, context)` it was trained on; its reply is read as a `GeneratedQuery` (the span from the first `{` to the last `}`) and goes through `check_generated`. A reply that isn't a query is `unsupported` ("Our model's reply wasn't a query."). `OurModelClient.complete(messages) -> (text, prompt_tokens, completion_tokens)` posts an OpenAI chat-completions request to `QUERY_MODEL_URL` and raises `LLMUnavailableError` if the server can't be reached or errors. The server is `training/serve_query_model.py` (its dependencies are in `training/requirements-serve.txt`, not the backend's).
  - `generate_answer(question: str, file_id: str, query_result: QueryResult, client: anthropic.Anthropic, *, search_client: OpenSearch | None = None, answer_model: str | None = None) -> AnswerResult` (#68): `answer_model` is the API model that writes the answer sentences when another model wrote the query (US-10-T-3); the result's `model` still names the query's model. It runs the guarded query from #67, rechecking its allowlists and file scope before execution. The result has `status` (`"answered"`, `"no_match"`, or `"unsupported"`), `answer`, `query` (the guarded body, or `None` when unsupported), `lines` (at most 20 `LogLine` evidence items), `model`, and `input_tokens`/`output_tokens` (query plus answer generation).
    - The answer model receives only the question, exact hit count, aggregations, the guarded query's `size`, `sort` and `aggs`, which evidence line shows each aggregation result, and at most 20 returned evidence lines. Long `raw`/`message` fields are truncated to 4,000 characters plus a truncation marker in the model prompt; returned `LogLine` values are preserved.
    - Nonzero count/aggregation queries with `size: 0` get a bounded evidence lookup using the same filters (US-4-T-8): each top-level `max`/`min` aggregation adds the matching line holding that value, each top-level `terms` aggregation adds the lowest-numbered matching line of each bucket (one extra search), then the first matching lines in `line_no` order fill the rest, without duplicates. Model answers have one or two sentence entries, each citing only supplied evidence lines; the app appends the checked citations.
    - An exact count of zero returns `"answered"` with `"There are 0 matching log lines."`, no citations and no answer-model call. This is a confirmed count, not insufficient evidence.
    - Other empty results, a missing index, or unusable/refused model output return `"no_match"` and `"I don't know."`. Unsupported queries preserve the query agent's explanation and do no I/O.
    - Empty questions raise `ValueError("Question is empty.")`; answer API failures raise `LLMUnavailableError`. Unsafe queries, search failures and incomplete search results propagate rather than becoming guessed answers. A supplied search client belongs to the caller; otherwise the function creates and closes one.
  - `fetch_block_lines(client, file_id: str, block_id: str) -> list[LogLine]` reads at most 200 lines for exactly that file and block in line order.
  - `summarize_block(block_id: str, lines: list[LogLine], client: anthropic.Anthropic, model: str | None = None) -> SummaryResult` returns `summarized` with at most five checked cited sentences, or `insufficient_evidence` with none.
- The upload endpoint gets `index_lines`, the block scorer and `index_anomalies` through FastAPI dependencies so tests can swap in fakes; the ask endpoint gets its LLM client from `get_llm_client`, its file context reader from `get_context_reader`, its search client from `get_answer_search_client` and our query model's client from `get_our_model_client` the same way. The summary endpoint reuses `get_llm_client` and gets one endpoint-owned OpenSearch client from `get_summary_search_client`. **Tests in CI must not need a running OpenSearch or an API key.**

### HTTP API

All errors use FastAPI's default shape: `{"detail": "Human-readable message."}`. CORS allows `http://localhost:5173`.

**`GET /api/health`** → `200 {"status": "ok"}`

**`POST /api/logs/upload`**: multipart form, field `file` (`.log` or `.txt`, up to 200 MB)

```json
201 { "file_id": "3f2a9c...", "filename": "hdfs_100k.log",
      "format": "hdfs",
      "lines_total": 100000, "lines_parsed": 99987, "lines_unparsed": 13,
      "blocks_total": 7940, "blocks_flagged": 667 }
```

- `400 {"detail": "File is empty."}`
- `400 {"detail": "Only .log and .txt files are supported."}`
- `413 {"detail": "File is larger than 200 MB."}`
- `500 {"detail": "The anomaly model is not available."}` when the model file for the detected format (`MODEL_PATH` for HDFS, `BGL_MODEL_PATH` for BGL) is missing or unusable. Blocks are scored before anything is indexed, so nothing is written. If storing the results fails after the lines were indexed, the upload returns `500 {"detail": "Internal Server Error"}` and the lines stay indexed.

`file_id` is a new UUID4 hex string per upload. `blocks_total` is the number of distinct blocks in the file and `blocks_flagged` how many the model flagged (see the `anomalies` index).
`format` is `"hdfs"`, `"bgl"` or `"unknown"`. Detection happens once per file
from at most its first 20 nonblank lines. An unknown-format file is accepted
with every line unparsed.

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
- `400 {"detail": "block_id must be an HDFS block or BGL node ID."}` (each
  value must match `blk_-?\d+` or
  `bgl_node_[A-Z0-9][A-Z0-9:_-]{0,63}`)

**`GET /api/logs/histogram`**: lines and flagged blocks per time bucket for one file (US-5-T-1, US-5-T-6, US-9-T-1)

Takes `file_id` (required), the same optional `q`, `level`, `start`, `end` and `block_id` filters as `GET /api/logs` with the same meaning, and an optional `interval`: one of `1m`, `5m`, `15m`, `1h`, `6h`, `1d`. Without `interval`, the server picks the smallest one that gives at most 200 buckets between the first and last matching line.

```json
200 { "interval": "15m",
      "buckets": [ { "start": "2008-11-09T20:30:00", "total": 812,
                     "levels": { "INFO": 790, "WARN": 22 }, "flagged": 3 } ] }
```

- `group_by` (US-9-T-1, #147) is optional: `level` (the default), `component` or `event_id`. Without it, or with `level`, the response is exactly as above. With `component` or `event_id` the response also has a top-level `"group_by"`, and each bucket has `groups` instead of `levels`:

  ```json
  200 { "interval": "15m", "group_by": "component",
        "buckets": [ { "start": "2008-11-09T20:30:00", "total": 812, "flagged": 3,
                       "groups": { "dfs.DataNode": 700, "dfs.FSNamesystem": 100, "other": 12 } } ] }
  ```

  The groups listed are the 10 values with the most lines in the whole range that matches the filters (ties: the smaller value first), the same 10 in every bucket, without the groups that have no lines in that bucket. `other` is `total` minus the listed groups, so it also holds lines with no value for the field (for example lines with no `event_id`), and it is left out when 0. The groups of a bucket always add up to its `total`. `start`, `total`, `flagged`, the filters and the interval work as above. With no matching lines the response is `"buckets": []` with the requested `group_by`.
- Buckets are sorted by `start` (UTC, aligned to the interval) and include empty buckets between the first and last matching line (`"total": 0, "levels": {}`). `total` is the sum of `levels`.
- Lines without a timestamp (unparsed lines) aren't counted.
- `flagged` (US-5-T-6, #143) is the number of flagged blocks of the file (see the `anomalies` index) whose `first_timestamp` falls in the bucket. It is always a non-negative integer, `0` when none started there, and it is only added to the buckets above: no bucket is added or extended for anomalies. Only `start`, `end` and `interval` affect it. `q`, `level` and `block_id` filter lines, not blocks, so a bucket with `"total": 0` can have `flagged` above 0. Blocks without a `first_timestamp` (stored before US-5-T-2, or with no timestamped line) aren't counted; re-upload the file. A missing `anomalies` index gives `flagged: 0` in every bucket.
- No matching lines (including an unknown `file_id`) returns `200` with `"buckets": []` and the requested interval, or `"1m"`; flagged blocks are not shown then.
- `400 {"detail": "group_by must be one of level, component, event_id."}` for any other value (case-sensitive, and an empty value too); no search runs.
- `400 {"detail": "interval must be one of 1m, 5m, 15m, 1h, 6h, 1d."}`; the same `start`, `end` and `block_id` errors as `GET /api/logs`.
- Search failures (lines or anomalies), partial or timed-out results, a top-groups result that isn't exact, and buckets whose level counts don't add up to their line count use `500 {"detail": "Internal Server Error"}`, never a partial or empty histogram.

**`GET /api/anomalies`** (#63)

| Param | Required | Notes |
|---|---|---|
| `file_id` | yes | from the upload response |
| `flagged_only` | no | default `true`; `false` returns all scored blocks |
| `page` | no | ≥ 1, default 1 |
| `page_size` | no | 1–200, default 50 |

```json
200 { "total": 146, "page": 1, "page_size": 50,
      "model": "lookup-rule-hdfs-v1",
      "items": [ { "block_id": "blk_-42", "score": 1.0, "flagged": true,
                   "first_line": 3, "last_line": 9, "line_count": 4,
                   "first_timestamp": "2008-11-09T20:36:10",
                   "last_timestamp": "2008-11-09T20:36:30" } ] }
```

The endpoint reads the stored `flagged` verdict, not a score threshold. Items are
sorted by `score` descending, then `block_id` ascending so tied scores paginate
consistently, including beyond OpenSearch's default 10,000-result window.
`first_timestamp` and `last_timestamp` are `null` for a block with no timestamped line and for blocks stored before these fields existed. `total` counts the matching blocks across all pages. `model` comes from all scored
blocks in this file, so it is retained even when no blocks match `flagged_only`
or the requested page is empty. Unknown files, files without scored blocks and a
missing `anomalies` index return `total: 0`, `items: []` and `model: ""`.
Invalid/missing parameters use FastAPI's default 422 validation response; search
failures and incomplete results use `500 {"detail": "Internal Server Error"}`.
Retrieval is injected through `get_anomaly_reader` for offline tests.

**`GET /api/anomalies/{block_id}/summary`** (#108): query parameter `file_id`
is required. It accepts any block that exists in the file; the anomaly frontend
normally calls it for flagged blocks, but the endpoint does not recheck the
stored anomaly verdict.

```json
200 { "status": "summarized",
      "sentences": [
        { "text": "The block was allocated but never stored.",
          "line_nos": [69736, 69737] }
      ],
      "model": "claude-haiku-5-5", "took_ms": 1840 }
```

- `status` is `summarized` or `insufficient_evidence`; the latter has an empty
  `sentences` list. Every summarized sentence is checked by `summarize_block`
  and cites only returned lines. Token usage is not exposed.
- Results are cached in `summaries` by file, block and configured model. A cache
  hit does not fetch log lines or call the language model. Both statuses cache.
- `400 {"detail": "block_id must be an HDFS block or BGL node ID."}` for a
  malformed HDFS block or BGL node unit ID.
- `404 {"detail": "Block not found in this file."}` when the block has no lines
  in that file, including when the `logs` index is missing.
- `422` (FastAPI's default) when `file_id` is missing.
- `502 {"detail": "The language model is unavailable."}` for a model outage.
- `500 {"detail": "Internal Server Error"}` for search, invalid-cache or cache
  write failures; an uncached result is never returned as though it were saved.

**`GET /api/accuracy`** (US-6-T-6): the latest accuracy report for the Accuracy page

- `200` with the JSON of the file at `ACCURACY_REPORT_PATH` (default `eval/results/latest_report.json`), unchanged; its format is in "Accuracy report" below.
- `404 {"detail": "No accuracy report yet."}` when the file doesn't exist.
- `500 {"detail": "The accuracy report can't be read."}` when it isn't valid JSON or doesn't match the format below: every field the page reads must be present with its type (strings for `generated_at` and the model and set names, whole numbers of 0 or more for `total` and `correct` in `questions` and each `by_answer_type` entry, numbers for each split's `precision`, `recall` and `f1`). Extra fields are allowed and returned.
- Read-only: the endpoint never writes or regenerates the report. The path comes from the `get_accuracy_report` dependency so tests can use a temporary file.

**`POST /api/ask`** (#69): JSON body `{"file_id": "3f2a9c...", "question": "How many ERROR lines are there?", "model": "api"}`

```json
200 { "status": "answered", "answer": "There are 2 ERROR lines (lines 3, 8).",
      "query": { "query": { "bool": { "...": "the guarded query that ran" } } },
      "lines": [ { "file_id": "3f2a9c...", "line_no": 3, "...": "same shape as GET /api/logs items" } ],
      "model": "claude-haiku-5-5",
      "usage": { "input_tokens": 1520, "output_tokens": 210 },
      "took_ms": 2310 }
```

- `status` is `"answered"`, `"no_match"` (answer `"I don't know."`) or `"unsupported"` (answer is the reason; `query` is `null`). `lines` holds at most 20 evidence lines. `usage` adds up the query step and the answer step. `took_ms` is the server's time in whole milliseconds.
- A `file_id` with no indexed lines returns `200` `no_match` with `"I don't know."`, no `query`, no `lines` and zero usage; the language model is not called.
- `model` (US-10-T-3) is optional: `"api"` (default) or `"ours"`. With `"ours"`, our fine-tuned model (`QUERY_MODEL_NAME`, served at `QUERY_MODEL_URL`) writes the query, the same guardrails apply, and the API model (`LLM_MODEL`) still writes the answer sentences. The response's `model` names the model that wrote the query, and `usage` adds our server's reported tokens to the answer step's. There is no fallback: if our model's server is down, the request gets the 502 below.
- `400 {"detail": "model must be api or ours."}` for any other `model` value; no model is called
- `400 {"detail": "Question is empty."}` for an empty or whitespace-only question
- `422` (FastAPI's default) when `file_id` or `question` is missing
- `502 {"detail": "The language model is unavailable."}` when either step can't reach the model
- `500 {"detail": "Internal Server Error"}` for an unsafe query, a search failure or an incomplete search result; no guessed answer is returned

**Frontend tip:** until the backend endpoints are merged, mock these exact responses so the frontend and backend meet in the middle.

### Accuracy report (`eval/results/latest_report.json`)

Written by `python -m eval.report` (US-6-T-3) and served by the Accuracy page (US-6-T-4):

```json
{ "generated_at": "2026-11-18T21:00:00Z",
  "questions": { "model": "claude-haiku-5-5", "set": "questions_v1", "total": 30, "correct": 24,
                 "by_answer_type": { "count": { "total": 12, "correct": 11 } } },
  "detector": { "model": "lookup-rule",
                "splits": { "hdfs_v1": { "precision": 0.995, "recall": 0.985, "f1": 0.990 },
                            "hdfs_v2": { "precision": 0.956, "recall": 1.000, "f1": 0.978 } } } }
```

- `generated_at` is UTC, to the second, ending in `Z`.
- `questions` comes from the latest `eval.run` details file. `by_answer_type` has one entry per answer type in the set.
- `detector.model` is `lookup-rule` (the default, used by the app's scoring) or `deeplog`. Its `splits` are the test scores recorded for those runs in `docs/results.md`.

## How we work

1. **One issue per branch**, from the latest `main`. Course tasks use `task/<task-id>` (see below). Other work uses `feature/<issue-number>-<short-name>` (spikes: `spike/<issue-number>-<short-name>`).
2. **Small pull requests.** Put `Closes #<n>` in the description and tick the Definition of Done in the PR template.
3. **At least one teammate reviews** before merging. CI must pass. Merge with a **merge commit**, not squash or rebase.
4. **Never commit** secrets, `.env`, datasets, or model files (`.gitignore` covers the common cases).
5. **Spikes** produce `spikes/<issue>-<name>/FINDINGS.md`: what you tried, what worked, what you recommend. Keep it short.
6. **Move your card on the Scrum board**: Sprint 3 → In progress (when you start) → In review (when your PR is ready for teammate review). It moves to Done when the PR merges and closes the issue. Keep draft work In progress and mention blockers at stand-up.

### Course tasks (graded every sprint)

Each person owns **at least two** tasks per sprint that follow the [course sprint task specification](https://github.com/scottyUX/Software-engineering-in-the-age-of-ai/blob/main/resources/cse115a-sprint-task-specifications.md). That document is the authority; this is the short version.

- **Task ID:** `US-<story>-T-<n>`, from the issue title: "Task 5.1" → `US-5-T-1`. Each ID is used once in this repository, ever. The ID appears in the task file name and front matter, the branch, both tags, the test names and the PR title.
- **Which tasks count:** one assignee only; at least 2 hours; changes behavior a user or another part of the system can observe (tests-only tasks don't count); finishable in 2–3 days including review.
- **Steps:**
  1. Copy [`docs/task-template.md`](docs/task-template.md) to `docs/tasks/sprint-<N>/<task-id>.md` and fill it in. Add a card to the Scrum board.
  2. `git switch -c task/<task-id>` from an up-to-date `main`.
  3. Commit the task file **alone**: `git add docs/tasks/sprint-<N>/<task-id>.md && git commit -m "<task-id>: task spec"`. Check `git status` first: nothing else may be staged.
  4. Before writing any code: `git tag <task-id>-base && git push origin task/<task-id> <task-id>-base`. Never amend, rebase or force-push this commit afterwards.
  5. Implement, with at least one test per acceptance criterion. Every test name starts with the task ID: `test_US_5_T_1_...` in Python, `'US-5-T-1 ...'` in TypeScript. Tests live in a `tests/` folder or `*.test.ts` files.
  6. Open the PR from your own account, titled `<task-id>: <title>`. Within `docs/tasks/` it changes only your task file. Before merging, `git log --oneline --reverse origin/main..` must list the task spec commit first.
  7. After the merge: `git tag <task-id>-done <merge commit sha> && git push origin <task-id>-done`, then add the PR in the Repo Metrics app.
- **Mistakes:** if the spec commit isn't first, or a tag is wrong, follow "Fixing mistakes" in the course specification, or ask a TA. Don't move a tag a teammate created.
- **Submitting in Repo Metrics:** the app checks the PR, not the issue. Common failures and what to do:
  - *"No task file was found in `docs/tasks/sprint-<N>/` in this PR."* The PR has no task file for that sprint. PRs made before we adopted this workflow (before Nov 18, 2026) have none and **can't be submitted**. Don't add a task file to an old or merged PR, and don't rewrite history to fake one. Instead, pick an unfinished task and do it through steps 1–7.
  - The folder must match the sprint you submit for: `docs/tasks/sprint-3/` for Sprint 3, `docs/tasks/sprint-4/` for Sprint 4. To submit a task for a sprint that has already ended, write it in that sprint's folder and say so openly in its Description (date written, and that it is late). Never backdate.
  - *"`<task-id>-done` tag on the merge commit"* fails: get the merge commit with `gh pr view <PR number> --json mergeCommit --jq .mergeCommit.oid`, then run step 7. Press **Re-check** in the app.
  - The course also expects the PR to be **reviewed** before it is merged, even though the app doesn't check it. Get a teammate's approval first.
  - Worked example: `docs/tasks/sprint-3/US-7-T-1.md` and PR #128, with the tags `US-7-T-1-base` and `US-7-T-1-done`.

## Rules for AI agents

- Start by reading this file and the assigned issue. **Propose a plan** (files to create or change, how you'll test) and wait for the human's OK before writing code.
- For a course task, the task file comes first: write it, commit it alone on `task/<task-id>`, push the `<task-id>-base` tag, and only then write code. Never amend, rebase or force-push that commit, and never move or delete tags without the human's OK.
- Stay inside the issue's scope and the owner's folders. Don't refactor or "improve" unrelated code.
- Follow the contracts above exactly: names, fields, status codes, error messages. If something is missing or ambiguous, ask; don't invent a new contract.
- Write tests alongside the code. Run `pytest` and `ruff check .` (backend) or `npm run lint && npm run build` (frontend) before saying you're done. After #125 merges, frontend changes also run `npm test`; merge that prerequisite before starting dependent frontend course tasks.
- Prefer simple, readable code with type hints. No new dependencies without saying why.
- Never push to `main` directly, never force-push shared branches, never commit secrets or data.
- When finished, summarize: what changed, how it was tested, anything left for a follow-up issue.

## Useful links

- Backlog and tasks: GitHub issues (`sprint-4` label and Sprint 4 milestone for committed work; #137 records scope decisions)
- Current kickoff and handoffs: [docs/sprint-4-kickoff.md](docs/sprint-4-kickoff.md)
- Sprint 4 stand-ups and burnup: [docs/sprint-4-scrum.md](docs/sprint-4-scrum.md) and [docs/sprint-4-burnup.csv](docs/sprint-4-burnup.csv)
- Sprint review and retrospective agenda (Tue Dec 1, release day): [docs/sprint-4-review-retro.md](docs/sprint-4-review-retro.md)
- Earlier sprints: kickoff guides `docs/sprint-1-kickoff.md` to `docs/sprint-3-kickoff.md`, and the [earlier-sprint materials audit](docs/sprint-3-preparation.md)
- Training workflow: `training/README.md`
- Results: `docs/results.md`
- Why we chose each tool and approach: `docs/decisions.md` (read before proposing a different tool)
- Dataset: [Loghub](https://github.com/logpai/loghub) (HDFS, BGL)
