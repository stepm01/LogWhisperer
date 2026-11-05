# Question-answering evaluation set

`questions_v1.jsonl` is the fixed 30-question quality bar for Story 4. Every
record has exactly these fields:

| Field | Meaning |
|---|---|
| `id` | Stable ID, `q001` through `q030` |
| `question` | Natural-language question sent to the ask API |
| `expected` | Exact independently verified answer |
| `answer_type` | `count`, `list`, `time`, or `yes_no` |
| `how_verified` | Reproducible direct-scan command and method |

Expected values use native JSON types: integers for `count`, arrays of strings
for `list`, ISO 8601 strings for `time`, and booleans for `yes_no`. Lists use a
canonical order so the file remains deterministic; the evaluation runner in
#70 may compare list answers as sets where order is not meaningful.

## Generate the fixed sample

Download and unzip the official HDFS_v1 dataset as described in
[`scripts/README.md`](../scripts/README.md), then run:

```bash
python3 scripts/make_demo_sample.py
```

The required `data/samples/hdfs_demo.log` has SHA-256:

```text
f214240dec34a90d3c7ccc130491c8ee745c4a1bfd16a18cf147a377fb9ef2c4
```

The verifier refuses a different sample so expected answers cannot silently
drift between teammates.

## Verify the answers

The verifier scans the sample directly. It does not use an LLM or OpenSearch.

```bash
python3 -m eval.verify
python3 -m eval.verify --id q016
```

Run the evaluation-data tests from the repository root:

```bash
backend/.venv/bin/pytest eval/tests
backend/.venv/bin/ruff check eval
```

The five exact example questions embedded in the #67 query-agent prompt are
intentionally excluded from this set.
