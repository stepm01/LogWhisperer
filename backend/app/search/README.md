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

## Offline tests

From `backend/`, run `pytest` and `ruff check .` with the backend dependencies
installed. `tests/test_indexing.py` uses the real client and bulk helper with
only HTTP dispatch mocked, so no OpenSearch service is required in CI.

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
