# OpenSearch spike (#14)

## What I tried

On 2026-10-21, ran OpenSearch **2.19.7** in Docker on macOS/ARM64, with
`opensearch-py` **2.8.0**, Python **3.12.0**, a 512 MiB JVM heap, one primary
shard, and no replicas. Security was disabled and port 9200 bound to localhost.
Used the exact `logs` mapping and document IDs from `AGENTS.md`, and reused
Andre's merged parser and models without changing production code.

Downloaded the official [Loghub HDFS_v1 archive](https://github.com/logpai/loghub)
from [Zenodo](https://zenodo.org/records/8196385/files/HDFS_v1.zip?download=1)
while #23's shared downloader was pending. Extracted the first 100,000 lines to
`data/samples/hdfs_100k.log` (14,100,833 bytes; SHA-256
`96cb9b6e43519dd84056542f80724455387f37edf313469404da0547d11f17a6`,
matching the Drain spike's sample). Data and generated JSON outputs stay local
and ignored. Setup and exact run commands are in [README.md](README.md).

## What worked

Indexed the **first 5,000 real lines**, all parsed and all INFO, using bulk
batches of up to 2,000 documents. Bulk submission took **0.738 s**; including
one final refresh took **0.839 s**. These are one local measurement, excluding
file parsing, startup, and download; they do not establish 100k-upload performance.
The timestamps span `2008-11-09T20:35:18`–`20:36:24` UTC.

| Experiment | Result | OpenSearch `took` |
|---|---|---|
| All lines for this file | 5,000 hits | 4 ms |
| `Receiving` over `message` and `raw` | 1,847 hits | 31 ms |
| Exact level `WARN` | 0 hits | 1 ms |
| Inclusive `20:35:18`–`20:36:18` UTC | 4,203 hits | 3 ms |
| `ERROR` per UTC minute | 0 hits; empty buckets | 3 ms |

All counts matched local Python counts. The script also checked returned
documents, `{file_id}:{line_no}` IDs, ascending line order, and histogram counts.
A separate file-scoped `term` count for `level=INFO` returned **5,000**.
An unknown file ID returned zero documents.

The entire 100k sample contains only INFO lines. To test positive ERROR and WARN
results, separately indexed **seven artificial control lines** (five parsed,
one malformed, one blank; reproduction in README). Checks passed: one WARN,
three ERRORs, minute counts **2 at 20:36** and **1 at 20:37**, four inclusive
range hits, and two keyword hits including the malformed line's `raw` text.
Controls use a separate UUID, so they do not affect the real-data results.

## Problems and recommendations

- **#27:** Use `opensearchpy.helpers.bulk` in batches, serialize with
  `model_dump(mode="json")`, create the mapping if missing, and propagate bulk
  failures. Refresh after the full upload so immediate browsing sees its lines;
  avoid refreshing every document or batch. The spike confirmed nullable fields
  and malformed raw lines index successfully.
- **#28/#32:** Keep `file_id` in `bool.filter`, use exact `term`/`terms` level
  filters, inclusive `gte`/`lte` timestamp filters, and `multi_match` for text.
  Request `track_total_hits: true` and sort on `line_no`. Build the production
  queries as a pure function for #33's offline tests.
- **Deep pagination needs a decision during #28:** verified that default
  `index.max_result_window` is **10,000** and `from=10000,size=1` returns HTTP
  400, even when the file has fewer results. Offset paging alone will not browse
  the full 100k sample. Choose a strategy within the existing page-based HTTP
  contract; see [OpenSearch pagination](https://docs.opensearch.org/2.19/search-plugins/searching-data/paginate/).
- `fixed_interval: "1m"` with UTC works for the histogram. The real sample's
  absence of ERRORs makes the positive control necessary; do not relabel INFO
  exception messages as ERRORs. This aggregation remains spike code.

## Validation

Six offline spike tests and six backend tests passed; Ruff passed for the backend
and spike. Live runs checked real data and separate controls, the exact mapping,
and per-file isolation while both files were indexed. No new Python dependencies
or backend/frontend changes were needed. Production indexing, pagination, and
filters belong to #27, #28, #32, and #33.
