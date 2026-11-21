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

## Score the question box

With the backend running:

```bash
python -m eval.run --questions eval/questions_v1.jsonl
```

The runner checks that `data/samples/hdfs_demo.log` is the fixed sample,
uploads it through `POST /api/logs/upload`, sends each question to
`POST /api/ask`, and prints accuracy (overall and per answer type), the
average time per answer and the total cost. Every wrong answer is printed with
what the runner read from it, so you can check the verdict. Full details go to
`data/processed/eval/` (git-ignored).

- `--file-id <id>`: reuse a copy of the sample you already uploaded.
- `--api <url>`: a backend other than `http://localhost:8000`.
- `--record "what changed" --who @you`: also add a row to `docs/results.md`.

### Without the ask endpoint (`--direct`)

To score without starting the backend, answer each question in this process
with the same backend functions `/api/ask` calls (`get_file_context`,
`generate_query`, `generate_answer`). It needs OpenSearch and
`ANTHROPIC_API_KEY`, but no running backend:

```bash
pip install -r backend/requirements.txt
docker compose up -d opensearch
set -a && . ./.env && set +a   # ANTHROPIC_API_KEY, and LLM_MODEL if you change it
python -m eval.run --direct
```

The runner checks the sample as above, then parses and indexes it itself the
way `POST /api/logs/upload` does, under a new `file_id`. `--file-id <id>` reuses
a copy that's already indexed. Without `ANTHROPIC_API_KEY` it stops before
indexing anything. `--api` isn't used.

**How answers are compared** (`eval/scoring.py`): by `answer_type`, never by
string match. Counts take the first number that isn't a time, date, block ID,
component or line citation ("two" counts as 2). Lists compare as sets of the
same kind of item (levels, components, block IDs or numbers), so order doesn't
matter but a missing or extra item does. Times accept ISO, "date time" and HDFS
forms. Yes/no reads a leading yes/no; otherwise the answer is split into
clauses (at punctuation, "and", "but", ...) and each reads as no (a negation or
a zero count) or yes (a positive count). The clauses most about the question
decide: those naming its level first, then those naming more of its block IDs
and components. Clauses that disagree make the answer unreadable. Unreadable
answers, including impossible timestamps, count as wrong, as does an answer
whose status isn't `answered`.

**Cost** comes from token counts. The runner reads
`usage: {"input_tokens", "output_tokens"}` from each `/api/ask` response (with
`--direct`, from `generate_answer`'s token counts, query step included) and
prices it with `PRICES` in `eval/run.py`. Without token counts, cost shows as
unknown.

## Our model vs the API model (`eval.compare`)

Story 10 compares our fine-tuned model (#151, #152) with the paid API model on
the same question set and the same sample. Run each model once:

```bash
python -m eval.run --questions eval/questions_v2.jsonl --model api
python -m eval.run --questions eval/questions_v2.jsonl --model ours --file-id <same file>
```

`--model` chooses the model `POST /api/ask` uses (the field #152 adds); the
default is `api`, so runs without it are unchanged. `--direct` answers with the
API model only, so `--direct --model ours` stops with a message.

Then build the table:

```bash
python -m eval.compare --api <api details.json> --ours <ours details.json> \
    --gpu-dollars-per-hour 0.34
```

It prints one row per model and writes the "Our model vs the API model" section
of `docs/results.md`: accuracy overall and per answer type, average time per
answer, and cost per 100 questions. The API model's cost comes from its token
counts; ours is the GPU's hourly price divided by throughput, and the section
says how each was computed. Running it again replaces that section. It stops
with exit code 1, and writes nothing, if a file is missing, the two runs
answered different questions, or a run is labelled with the other model.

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
