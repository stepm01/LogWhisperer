# OpenSearch spike (#14)

Run these commands from the repository root. Requires Python 3.11+ and Docker
Compose, with Docker running and port 9200 available. The spike reuses the
backend's dependencies, models, and parser; it adds no Python dependencies.

## Prepare Python and data

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
```

If using `uv`, the equivalent is `uv venv --python 3.12 .venv` followed by
`uv pip install --python .venv/bin/python -r backend/requirements.txt`.

Use `data/samples/hdfs_100k.log` from issue #23 when available. While #23 is
pending, this one-off setup obtains the first 100,000 lines of the official
[Loghub HDFS_v1 archive](https://zenodo.org/records/8196385/files/HDFS_v1.zip?download=1).
The download is about 178 MiB. Loghub allows research and academic use;
see its [dataset attribution and license](https://github.com/logpai/loghub#-license).
This setup is local to the spike; the shared downloader belongs to #23.

```sh
mkdir -p data/raw data/samples
# data/raw is already ignored; keep the sample local as well.
printf '\n/data/samples/hdfs_100k.log\n' >> .git/info/exclude
curl -fL --retry 2 'https://zenodo.org/records/8196385/files/HDFS_v1.zip?download=1' \
  -o data/raw/HDFS_v1.zip
.venv/bin/python - <<'PY'
from itertools import islice
from pathlib import Path
from zipfile import ZipFile

with ZipFile('data/raw/HDFS_v1.zip') as archive:
    member = next(name for name in archive.namelist() if Path(name).name == 'HDFS.log')
    with archive.open(member) as source:
        with open('data/samples/hdfs_100k.log', 'wb') as target:
            target.writelines(islice(source, 100_000))
PY
git check-ignore data/raw/HDFS_v1.zip data/samples/hdfs_100k.log
```

## Run the experiment

```sh
docker compose -f spikes/14-opensearch/compose.yaml up -d --wait --wait-timeout 180
PYTHONPATH=backend .venv/bin/python spikes/14-opensearch/spike.py --limit 5000
```

The Compose project runs OpenSearch 2.19.7 with a 512 MiB JVM heap and binds
only `127.0.0.1:9200`. Security is disabled for local development. Docker Desktop
should have at least 4 GiB available. See the official
[Docker setup](https://docs.opensearch.org/2.19/install-and-configure/install-opensearch/docker/).

The script creates `logs` with the exact mapping in `AGENTS.md`, one primary
shard, and zero replicas for this single-node experiment. It refuses an existing
mapping that differs. Each run uses a new UUID4 hex `file_id`, so runs can coexist
without overwriting each other. Document IDs are `{file_id}:{line_no}`.
It indexes in batches of up to 2,000 documents, then refreshes once before
searching. It does not delete existing data.

Output is JSON containing version numbers, indexing timings, the full query
requests, exact hit counts, sample line numbers, and histogram buckets.
The four experiments are:

- Full-text `Receiving` over `message` and `raw`.
- Exact `WARN` level filter.
- Inclusive timestamp range from the earliest parsed timestamp through one minute
  later, treating timestamps as UTC.
- `ERROR` lines grouped into UTC minute buckets, omitting empty minutes.

An additional unfiltered query verifies the indexed count. Every query is scoped
to the current file, requests exact totals, and sorts by `line_no`.
The script compares results against local input counts, compares returned
documents and IDs, and checks the histogram against Python minute counts. A
mismatch, partial search response, or bulk error exits unsuccessfully.
The Python keyword check is specific to the fixed word `Receiving`; it is not
a general implementation of the OpenSearch text analyzer.

The input path is an optional positional argument. `--url` overrides
`OPENSEARCH_URL`, which defaults to `http://localhost:9200`.
For example, keep the full experiment output in ignored storage:

```sh
PYTHONPATH=backend .venv/bin/python spikes/14-opensearch/spike.py --limit 5000 \
  > data/raw/spike14-results.json
```

## Positive histogram and malformed-line control

The real sample may have no `ERROR` lines. Run this separately to verify positive
histogram counts, inclusive range endpoints, blank/malformed-line preservation,
and keyword matching on an unparsed line. These seven artificial control lines
are not part of the real sample or its reported results.

```sh
.venv/bin/python - <<'PY'
from pathlib import Path

Path('data/raw/spike14-controls.log').write_text(
    '081109 203600 1 INFO dfs.DataNode: Receiving blk_-1\n'
    '081109 203615 2 ERROR dfs.DataNode: failure blk_1\n'
    '081109 203659 2 ERROR dfs.DataNode: failure blk_1\n'
    '081109 203700 3 ERROR dfs.DataNode: failure blk_2\n'
    '081109 203701 4 WARN dfs.DataNode: timeout blk_2\n'
    'Receiving unparsed log\n'
    '\n'
)
PY
PYTHONPATH=backend .venv/bin/python spikes/14-opensearch/spike.py data/raw/spike14-controls.log
```

Expected: 7 indexed, 5 parsed, 2 keyword hits, 1 WARN, 4 inclusive time-range hits,
and 3 ERRORs in buckets `20:36:00Z: 2` and `20:37:00Z: 1`.

## Offline checks and shutdown

```sh
PYTHONPATH=backend .venv/bin/python -m pytest spikes/14-opensearch -q
.venv/bin/ruff check --config backend/pyproject.toml spikes/14-opensearch
docker compose -f spikes/14-opensearch/compose.yaml down
```

The tests do not require OpenSearch. `down` keeps the spike's named data volume;
add `--volumes` only to discard that experiment's indexed data.
Findings and production recommendations are in [FINDINGS.md](FINDINGS.md).
