# Spike 3 (#16): LLM turns a question into an OpenSearch query

**Question:** can a cheap Claude model turn plain-English questions about a log file into correct OpenSearch queries for our `logs` index, and what does it cost?

**Answer:** yes. Claude Haiku 4.5 and Claude Haiku 5.5 each got **5 of 5** questions right. Each question cost **$0.0015** on Haiku 4.5 and **$0.00025** on Haiku 5.5, and took about 2 seconds. Five questions is far too few to estimate accuracy; the 30-question evaluation set (#66) will do that.

## What I did

- **Data:** 100,000 consecutive lines of Loghub HDFS_v1, starting at 2008-11-10 02:00:00 (they end at 03:49:31): 86,672 INFO and 13,328 WARN lines.
  - I didn't use the first 100k lines of the file: they are all INFO and cover only 13 minutes, so warning and time questions would all have 0 as the answer.
  - HDFS has no ERROR lines at all.
  - The sample was indexed with the backend's own `parse_line` and `index_lines` as `file_id` `spike16`.
- **Prompt** (`ask.py`):
  - the system prompt holds the `logs` mapping from AGENTS.md, the HDFS line format, and notes on each field;
  - the user message holds the file's time range and the question.
- **Output:** structured output (`messages.parse` with a Pydantic model) returns three things:
  - `answer_type`: `count`, `lines` or `top_value`;
  - `query_json`: the query body;
  - a one-line `explanation`.
- **Guard rails (added by the app, not the model):**
  - the query is wrapped in a `file_id` filter;
  - only `query`, `aggs`, `size`, `sort` and `_source` are allowed;
  - hits are always counted exactly (`track_total_hits`);
  - `size` is capped at 1,000.
- **Grading** (`run_eval.py`): the correct answers are computed directly from the parsed lines in Python, without OpenSearch. Each generated query is run, and its count, list of line numbers or top bucket is compared with the correct answer.

## Results

| # | Question | Tests | Correct answer | Haiku 4.5 | Haiku 5.5 |
|---|---|---|---|---|---|
| 1 | How many warnings are in this log? | level filter | 13,328 | ✅ | ✅ |
| 2 | How many warnings were logged between 3:00 and 3:30 am? | level + time range | 3,957 | ✅ | ✅ |
| 3 | Show me every log line about block blk_2422919360811368763 | keyword field, list | 10 lines | ✅ | ✅ |
| 4 | Which component logged the most warnings? | aggregation | `dfs.DataNode$DataXceiver` | ✅ | ✅ |
| 5 | How many times did deleting a block fail because the block wasn't found? | paraphrase, full text | 50 | ✅ (lucky) | ✅ |

| Model | Correct | Avg. time | Avg. tokens in / out | Cost per question | Cost per 100 |
|---|---|---|---|---|---|
| `claude-haiku-4-5` | 5/5 | 2.5 s | 960 / 103 | $0.00148 | $0.148 |
| `claude-haiku-5-5` | 5/5 | 2.2 s | 1,170 / 257 | $0.00025 | $0.025 |

Every generated query is in `results.json`.

**What the queries show:**

- **Q5 passed partly by luck on Haiku 4.5.**
  - Its query was `match "delete block"` AND `match "not found"`. Each `match` accepts *any* of its words, so on other data it would also count unrelated lines that merely mention "block" and "not".
  - Haiku 5.5 used `match "delete"` AND `match_phrase "not found"`, which is tighter but still not exact.
  - Free-text questions are where the eval set (#66) needs the most cases.
- **The time range of the file is essential.** "3:00 am" only works because the app tells the model the file covers 2008-11-10. Without it, the model would have to guess the date.
- **Inclusive vs exclusive end times differ between models.** Haiku 4.5 used `lte 03:30:00` and Haiku 5.5 used `lt`. It made no difference here, but it will matter for other questions. The prompt should say which to use (our `/api/logs` treats `end` as inclusive).
- **Models ask for very large sizes.** Haiku 4.5 asked for 100,000 lines for Q3. The server-side cap is required. With #67's cap of 200, the answer has to say when it's showing only part of the result.
- **Haiku 5.5 thinks before answering** (adaptive thinking is on by default), so it writes about 2.5× more output tokens. It is still about 6× cheaper because its price per token is 10× lower.
- No invalid JSON, no disallowed keys and no refusals in 10 calls.

## Recommendation for #67 (query agent)

1. **Default `LLM_MODEL` to `claude-haiku-5-5`.** It had the same accuracy here, was slightly faster, cost about 6× less, and wrote the tighter Q5 query. The #67 issue currently names Haiku 4.5. One API key works for every model, so switching is a single `.env` line, and #70's evaluation runner can compare the two on all 30 questions.
2. **Keep these patterns:**
   - the model writes only the query, and the server adds `file_id`, the allowed-key list and the size cap;
   - structured output for the response;
   - the file's time range in every request.
3. **Add to the prompt:**
   - end times are inclusive;
   - use `match_phrase` for multi-word phrases;
   - always sort lists by `line_no`;
   - a few example question → query pairs, as the issue asks.
4. **Reuse the grading idea for #70.** Compare by answer type (count, set of line numbers, top value) rather than by text. The correct answers come from Python, never from OpenSearch.

## How to run it

```bash
# data: unzip HDFS_v1 into data/raw/HDFS_v1/ (see spikes/17-baseline-model/FINDINGS.md)
start=$(grep -n -m1 '^081110 02' data/raw/HDFS_v1/HDFS.log | cut -d: -f1)
tail -n +$start data/raw/HDFS_v1/HDFS.log | head -n 100000 > data/processed/hdfs_spike16_100k.log
cd spikes/16-llm-query
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q            # 9 tests, no API key or OpenSearch needed
.venv/bin/python index_sample.py   # needs OpenSearch on localhost:9200
.venv/bin/python run_eval.py   # needs OpenSearch and ANTHROPIC_API_KEY in the repo-root .env; ~$0.01
```
