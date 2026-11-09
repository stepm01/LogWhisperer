# Log indexing

The upload endpoint can import `index_lines` from `app.search` and supply it
through its FastAPI dependency, as agreed in `AGENTS.md`:

```python
from app.search import index_lines

indexed = index_lines(file_id, parsed_lines)
```

`parsed_lines` is a `list[ParsedLine]`; the return value is the number indexed.
The function creates `logs` with the agreed mapping if it is missing, and uses
`{file_id}:{line_no}` document IDs. It sends batches of up to 2,000 documents
with `opensearchpy.helpers.bulk`, then refreshes once before returning so a
subsequent search sees all of the uploaded lines. The input models are unchanged.

The client reads `OPENSEARCH_URL` when created (default
`http://localhost:9200`; use `http://opensearch:9200` inside Compose) and is closed
after the operation. Creating a client makes no request. Empty input returns
zero without creating a client or index. No additional dependencies are needed.

Transport, mapping, and bulk errors propagate to the caller; a failed refresh
also prevents a successful return. Earlier batches may have been stored before
an error. Retrying the same file ID and line numbers overwrites those documents
instead of creating duplicates. Each new upload supplies a new file ID.

## Event IDs (#59)

The parser assigns each matched message its canonical Loghub HDFS_v1 event ID
(`E1`–`E29`). Unmatched messages and unparsed lines get `event_id: null`.
The definitions and matcher are bundled in `app/parsing/events.py`, so parsing
needs no dataset files, network access or additional dependencies.

New indices include `event_id` as a `keyword`. For an existing index, the indexer
adds that mapping before sending any documents, including when another upload
wins the index-creation race. Mapping failures propagate before bulk indexing.
Older documents remain readable with `event_id: null`; this change does not
backfill them. Re-upload files to populate their event IDs.

`tests/test_events.py` covers all 29 IDs and compares a complete 12-line block
fixture with Loghub's independently published event counts. The fixture is the
complete `blk_4069624653932564389` from `HDFS_v1.zip/HDFS.log`; its expected counts
come from `preprocessed/Event_occurrence_matrix.csv` in the same archive.
The dataset archive and 100k sample remain local and git-ignored.

## Offline tests

From `backend/`, run `pytest` and `ruff check .` with the backend dependencies
installed. `tests/test_indexing.py` uses the real client and bulk helper with
only HTTP dispatch mocked, so no OpenSearch service is required in CI.

`tests/test_queries.py` tests `build_logs_query` and `parse_time_filter` directly:
all 16 subsets of keyword, levels, start, and end; exact file scoping, totals,
and sorting; blank keywords; inclusive bounds; UTC normalization; invalid dates;
and independent inputs and output dictionaries. It constructs no search client
and uses no dataset or network mocks. Run the focused suite from `backend/`:

```sh
OPENSEARCH_URL=http://127.0.0.1:1 python -m pytest -q tests/test_queries.py
```

API error responses and filter forwarding remain covered in `test_logs.py`;
`test_retrieval.py` checks that the same query reaches counts and every page seek
using mocked HTTP dispatch.

## Manual 100k check

With OpenSearch 2.x running locally and the shared sample downloaded, run from
the repository root. Set `OPENSEARCH_URL` to target a different local node.
The sample and generated results stay outside Git.

```sh
PYTHONPATH=backend .venv/bin/python - <<'PY'
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from app.parsing import parse_line
from app.search import index_lines
from app.search.client import get_client

file_id = uuid4().hex
with Path('data/samples/hdfs_100k.log').open(encoding='utf-8', newline='') as source:
    lines = [parse_line(raw, number) for number, raw in enumerate(source, 1)]
assert len(lines) == 100_000
started = perf_counter()
indexed = index_lines(file_id, lines)
elapsed = perf_counter() - started
client = get_client()
try:
    query = {'query': {'term': {'file_id': file_id}}}
    assert indexed == client.count(index='logs', body=query)['count'] == 100_000
    # A retry uses the same IDs, so the count must remain unchanged.
    assert index_lines(file_id, lines[:2]) == 2
    assert client.count(index='logs', body=query)['count'] == 100_000
    print({'file_id': file_id, 'indexed': indexed, 'index_and_refresh_seconds': elapsed})
finally:
    client.close()
PY
```

Validated on 2026-10-21 with Python 3.12.0, opensearch-py 2.8.0, and a fresh
OpenSearch 2.19.7 Docker node on macOS/ARM64 with a 512 MiB JVM heap. Creating
the mapping, indexing 100,000 lines, and refreshing took **7.050 seconds**;
parsing and container startup were excluded. The immediately searchable count
was 100,000. Stored documents at lines 1, 50,000, and 100,000 matched the input;
retrying two lines kept the count unchanged. A separate file with overlapping
line numbers and a malformed line retained its own three documents and left
the first file unchanged. All 20 backend tests and Ruff passed locally.

## Paginated browsing (#28)

`GET /api/logs?file_id=<upload-id>&page=1&page_size=50` returns the exact `total`,
requested `page` and `page_size`, and `items` in ascending `line_no` order.
`file_id` is required; `page` defaults to 1 and must be at least 1;
`page_size` defaults to 50 and must be between 1 and 200. Invalid parameters use
FastAPI's default 422 validation response. Unknown files, an absent `logs` index,
and pages beyond the last result return an empty `items` list. A page beyond the
end still returns the file's exact total.

The endpoint uses the existing `LogLine` schema and injects retrieval through
`app.api.logs.get_log_reader`, which HTTP tests replace with a fake. Query
construction lives in the pure `app.search.queries.build_logs_query` function;
client operations live in `app.search.retrieval`. Search failures and incomplete
responses use FastAPI's default 500 error body.

Within the default 10,000-result window, retrieval uses one offset query. Deeper
pages count first, then seek through `search_after` sort values in batches of up
to 10,000, with `_source` disabled while skipping. This keeps the page-based HTTP
contract and the default OpenSearch settings. Out-of-range requests stop after
the count. The implementation follows the documented
[pagination mechanisms](https://docs.opensearch.org/2.19/search-plugins/searching-data/paginate/).

Deep random pages need more internal requests as the offset grows. Results are
live reads rather than a Point in Time snapshot; edits during a request can
change the page and total. Uploaded files are normally read-only after indexing.

Run the API from `backend/` with `../.venv/bin/uvicorn app.main:app --reload`,
then request:

```sh
curl -G http://localhost:8000/api/logs \
  --data-urlencode 'file_id=<upload-id>' \
  --data-urlencode 'page=201' \
  --data-urlencode 'page_size=50'
```

The live 100k check exercised the complete FastAPI application against the
OpenSearch 2.19.7 node described above. All returned fields matched the original
sample lines. Selected results from one local run (not a performance guarantee):

| Page | Page size | Returned lines | Request time |
|---|---|---|---|
| 201 | 50 | 10,001–10,050 | 0.244 s |
| 2,000 | 50 | 99,951–100,000 | 0.589 s |
| 6,667 | 15 | 99,991–100,000 (last partial page) | 0.296 s |
| 2,001 | 50 | Empty; total still 100,000 | 0.006 s |

Checks also covered default parameters, the 10,000-result boundary, a page
straddling that boundary, maximum page size, a page number of `10**30`, unknown
files, and a separate file whose last page held an unparsed line. All 49 backend
tests and Ruff passed locally; the tests require no running OpenSearch.

## Keyword, level, and time filters (#32)

The same endpoint accepts optional `q`, repeatable `level`, `start`, and `end`.
For example:

```sh
curl -G http://localhost:8000/api/logs \
  --data-urlencode 'file_id=<upload-id>' \
  --data-urlencode 'q=Receiving' \
  --data-urlencode 'level=WARN' \
  --data-urlencode 'level=ERROR' \
  --data-urlencode 'start=2008-11-09T20:36:00Z' \
  --data-urlencode 'end=2008-11-09T20:37:00Z'
```

- `q` uses `multi_match` over `message` and `raw`, including unparsed raw text.
  Blank or whitespace-only text adds no keyword constraint. Text is analyzed
  using OpenSearch's default full-text behavior.
- `level` matches any selected value exactly, so `WARN` plus `ERROR` means either
  level. The level group combines with the other filters using AND.
- Time bounds use inclusive `gte` and `lte`. Either bound can be omitted.
  Date-times without an offset are treated as UTC; explicit offsets and `Z` are
  normalized to UTC. Date-only values, invalid dates, and empty time values
  return 400 with `{"detail": "start must be an ISO 8601 date-time."}` or the
  equivalent message for `end`. A reversed valid range matches no documents.

`total` counts all matching documents before pagination. The exact same filter
query is used for counting, cursor seeks, and the returned page, including pages
past 10,000 filtered matches. Results remain sorted by `line_no`.

`app.search.queries.LogFilters` stores immutable, validated filter values passed
from the API to retrieval. `parse_time_filter` and `build_logs_query` are pure
functions. The `get_log_reader` dependency now supplies a callable taking
`(file_id, page, page_size, filters)`; direct calls to `read_logs` and
`build_logs_query` can omit the filters argument to retain unfiltered behavior.

Validated on 2026-10-24 against the existing OpenSearch 2.19.7 100k index and
separate synthetic control uploads. All **32 combinations** (every subset of
keyword, levels, start, and end on each dataset) matched independent Python
counts and line numbers. The real sample has only INFO lines; controls supplied
WARN/ERROR, exact time boundaries, an unparsed keyword match, and a second file
that would otherwise match. All four filters together selected control lines
2 and 3. Equivalent UTC offsets, reversed ranges, invalid-date responses, and
unknown files also passed.

`Receiving` matched **23,635** real lines. Filtered deep, last, and out-of-range
pages all retained that total and returned the expected matching line numbers.
All **74 backend tests** and Ruff passed locally without requiring OpenSearch
for the tests. The stale HTTP fixture was made independent of parser newline
handling; the production parser was unchanged. The standalone pure query-builder
regression matrix added for #33 is described under Offline tests above.
