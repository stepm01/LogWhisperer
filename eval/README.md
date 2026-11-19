# Question-answering evaluation set

`questions_v1.jsonl` is the fixed 30-question quality bar for Story 4.
`questions_v2.jsonl` grows it toward the 100 questions Story 6 asks for: the 30
v1 records unchanged (so old scores stay comparable), then q031–q065 (Task 6.1:
counts, lists, times and yes/no per level, component and block, including time
ranges that cross midnight). Task 6.2 appends q066–q100. Every record has
exactly these fields:

| Field | Meaning |
|---|---|
| `id` | Stable ID: `q001`–`q030` in v1, continuing in v2 |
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
python3 -m eval.verify --questions eval/questions_v2.jsonl
python3 -m eval.verify --questions eval/questions_v2.jsonl --id q033
```

Each question has its own verifier in `VERIFIERS` (`eval/verify.py`); a new
question needs one before its answer is recorded.

Run the evaluation-data tests from the repository root:

```bash
backend/.venv/bin/pytest eval/tests
backend/.venv/bin/ruff check eval
```

The five exact example questions embedded in the #67 query-agent prompt are
intentionally excluded from both sets.

## Accuracy report

After a question run (`python -m eval.run`), put the question box's accuracy
next to the anomaly detector's scores:

```bash
python -m eval.report
```

It reads the newest details file in `data/processed/eval/` (or `--run <file>`)
and the detector's test scores on `hdfs_v1` and `hdfs_v2` from the run tables
in `docs/results.md`, and then:

- prints them in one table;
- fills in the "Current models used by the app" table in `docs/results.md`,
  keeping its "Chosen because" column;
- writes `eval/results/latest_report.json` for the Accuracy page (format in
  AGENTS.md).

`--detector deeplog` reports the DeepLog LSTM instead of the lookup rule the
app uses. The report makes no API calls, so it's free to run. Commit the two
changed files when the numbers should be shared.
