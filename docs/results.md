# Results

The summary of every training run worth keeping. Full details live in Weights & Biases. How this works: [training/README.md](../training/README.md).

## Current models used by the app

| Task | Run | Split | Test score | Chosen because |
|---|---|---|---|---|
| Anomaly detection | spike17-unseen-vector, spike17-unseen-vector-v2 | hdfs_v1, hdfs_v2 | F1 0.990 / 0.978 | Best test F1 on both splits; the DeepLog-style LSTM scores lower (0.897 / 0.840) |
| Question answering | eval-questions_v2-claude-haiku-5-5-2026-11-29 | questions_v2 | 64/65 (98.5%) | The app's configured model (`LLM_MODEL`); 30/30 on questions_v1, above Story 4's target of 28 |

## Anomaly detection runs

Score: precision, recall and F1 on the **test** set.

| Date | Run name | Who | Dataset / split | What changed | Precision | Recall | F1 | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| 2026-10-23 | spike17-iforest-tfidf | @stepm01 | HDFS / hdfs_v1 | Baseline: Isolation Forest on TF-IDF event counts, threshold tuned on validation ([#17](../spikes/17-baseline-model/FINDINGS.md)) | 0.843 | 0.578 | 0.686 | — | — |
| 2026-10-23 | spike17-unseen-vector | @stepm01 | HDFS / hdfs_v1 | Sanity check, not a model: flag count vectors never seen in normal training blocks ([#17](../spikes/17-baseline-model/FINDINGS.md)) | 0.995 | 0.985 | 0.990 | — | — |
| 2026-11-01 | deeplog-hdfs-v1 | @stanleys12 | HDFS / hdfs_v1 | DeepLog-style LSTM on block event sequences, window 10, END token, k = 5 chosen on validation ([#61](../training/README.md#the-anomaly-model-deeplog-style-lstm-61)) | 0.883 | 0.912 | 0.897 | [run](https://forge.coreweave.com/wandb/log-whisperer/logwhisperer/runs/fq8z70ax) | [model](https://huggingface.co/logwhisperer-models/logwhisperer/tree/main/deeplog-hdfs-v1) |
| 2026-11-08 | spike17-iforest-tfidf-v2 | @Gantaaa | HDFS / hdfs_v2 | Same Isolation Forest as the v1 row, on the chronological split. Threshold tuned on validation (3.5% anomalous); test is only 1.5% anomalous, which lowers precision (#60) | 0.364 | 0.913 | 0.521 | — | — |
| 2026-11-08 | spike17-unseen-vector-v2 | @Gantaaa | HDFS / hdfs_v2 | Same lookup rule as the v1 row, on the chronological split. Still F1 0.978, so v2 is only slightly harder for it than v1 (#60) | 0.956 | 1.000 | 0.978 | — | — |
| 2026-11-13 | deeplog-hdfs-v2 | @stanleys12 | HDFS / hdfs_v2 | Same LSTM and settings as deeplog-hdfs-v1, on the chronological split. k = 5 chosen on validation ([#61](../training/README.md#the-anomaly-model-deeplog-style-lstm-61)) | 0.726 | 0.996 | 0.840 | [run](https://forge.coreweave.com/wandb/log-whisperer/logwhisperer/runs/e4o2e933) | [model](https://huggingface.co/logwhisperer-models/logwhisperer/tree/main/deeplog-hdfs-v2) |
| 2026-11-25 | lookup-rule-bgl-v1 | @stepm01 | BGL / bgl_v1 | The HDFS lookup rule on BGL: one unit per node in each 100,000-line piece, chronological split (#144, commit `813c682`). Validation: P 0.180, R 0.978, F1 0.304 | 0.056 | 0.998 | 0.107 | [run](https://forge.coreweave.com/wandb/log-whisperer/logwhisperer/runs/w8ov9pn1) | [model](https://huggingface.co/logwhisperer-models/logwhisperer/tree/main/lookup-rule-bgl-v1) |
| 2026-11-25 | lookup-rule-bgl-v2 | @stepm01 | BGL / bgl_v1 | Lookup rule v2 (#184, commit `c7ea23d`): counts only the 84 events seen in training and caps each count at 3, chosen on validation (caps 1–8 and none). Validation: P 0.749, R 0.878, F1 0.809. **Second rule measured on bgl_v1's test part** | 0.829 | 0.574 | 0.678 | [run](https://forge.coreweave.com/wandb/log-whisperer/logwhisperer/runs/nk7nefcq) | [model](https://huggingface.co/logwhisperer-models/logwhisperer/tree/main/lookup-rule-bgl-v2) |

**Does the LSTM beat the lookup rule? No, on either split.** On hdfs_v1, test F1 is 0.897 against 0.990 (two more seeds: 0.903 and 0.894). On hdfs_v2 it is 0.840 against 0.978 (two more seeds: 0.809 and 0.853). It is well ahead of Isolation Forest on both (0.686 and 0.521).

- **Where it falls short:** most missed anomalies look normal one step at a time. What's wrong with them is the combination of events in the block, which the lookup rule checks directly and a next-event model only sees indirectly. Its false alarms come from normal blocks whose threads interleave in a less common order (mostly events E25, E21 and E18).
- **hdfs_v2 didn't change the picture.** The chronological split was meant to stop the lookup rule from simply recognising patterns seen in training, but test blocks still repeat them: the rule still finds every anomaly. The LSTM also catches almost all of them (recall 0.996) but flags about 630 of 113,334 normal test blocks (0.6%) against the rule's 77. Because only 1.5% of test blocks are anomalous (3.5% in validation), those false alarms cost a lot of precision.
- **Where it can still win:** blocks whose event pattern never appeared in training. The rule can't score those at all; the LSTM can. Neither split has many, so this needs a dataset with more drift (for example BGL) to show.

**On BGL the lookup rule finds almost every anomaly but drowns it in false alarms** (test F1 0.107: 9,308 of 9,328 anomalous units found, but 155,855 of 159,640 normal units flagged).

- **Why:** BGL changes over time. In validation, 50,102 of the 57,891 false alarms contain one event, B70 (`iar <*> dear <*>`, a register dump logged at INFO level). It first appears in August 2005, after the training period, so no normal training unit has it. A rule that flags anything unseen can't tell a new kind of normal message from a failure. Checking which events appear instead of how often doesn't help (validation F1 0.324).
- **On the demo file** (`bgl_demo.log`, inside the test period but chosen for having many alerts): 4,894 of 7,047 nodes are flagged and 3,604 of those are truly anomalous (precision 0.74, recall 0.997). So flagged nodes in the demo are mostly real, but this is not the test score.
- **v2 (#184) cuts the false alarms by 99%** (test: 1,105 instead of 155,855; F1 0.678 instead of 0.107). It only counts events that appear somewhere in training, and it caps each event's count at 3. So a new kind of normal message, or 40 repeats instead of 12, no longer flags a unit. The cap was chosen on validation only (cap 3, F1 0.809 against 0.728 with no cap). The test part was then scored once more. That makes v2 the second rule measured on it, so read the test number as slightly optimistic.
- **What v2 gives up:** recall drops from 0.998 to 0.574. Of the 3,976 missed anomalous test units, almost all contain a kind of failure that never appears in training, which v2 ignores by design. Examples are `ciod: Error reading message prefix…` (B32) and `ciod: generated <*> core files…` (B34); 1,954 of the missed units have no counted event at all.
- **On the demo file** with v2: 3,091 of 7,047 nodes are flagged and 95% of them are real (precision 0.953, recall 0.815, F1 0.879). The backend uses v2 for BGL (#145).
- **What would do better:** count a never-seen event when its line is ERROR, FATAL or FAILURE (the backend's model input would need the level), or a model that can judge unseen events such as DeepLog (#61). That is follow-up work.

## Question answering runs

Score: accuracy on the evaluation questions (see #6).

| Date | Run name | Who | Model | What changed | Accuracy | Avg. time per answer | Cost per 100 questions | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-01 | spike16-haiku-4-5 | @stepm01 | `claude-haiku-4-5` | Spike: question → OpenSearch query, 5 questions only, not the eval set ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.5 s | $0.148 | — | — |
| 2026-11-01 | spike16-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | Same 5 questions ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.2 s | $0.025 | — | — |
| 2026-11-19 | eval-questions_v1-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | First live run of the 30 questions, before US-4-T-8: 10 answers rejected for lacking a supporting line, 1 scorer miss | 19/30 (63%) | 4.5 s | $0.086 | — | — |
| 2026-11-19 | eval-questions_v1-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | US-4-T-8: answer step cites lines that show aggregation results; scorer citation fix | 30/30 (100%) | 3.8 s | $0.080 | — | — |
| 2026-11-20 | eval-questions_v2-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | Sprint 4 run on the 65-question set (after US-4-T-8) | 61/65 (94%) | 4.0 s | $0.089 | — | — |
| 2026-11-29 | eval-questions_v2-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | End-of-Sprint-4 run on the 65-question set through `/api/ask` (#154); also the API side of the model comparison | 64/65 (98%) | 4.9 s | $0.089 | — | — |

## Our model vs the API model

| Model | Details file | Accuracy | count | list | time | yes_no | Avg. time per answer | Cost per 100 questions |
|---|---|---|---|---|---|---|---|---|
| API model (`claude-haiku-5-5`) | `eval-questions_v2-claude-haiku-5-5-2026-11-29.json` | 64/65 (98%) | 25/26 | 18/18 | 12/12 | 9/9 | 4.9 s | $0.089 |
| Our model (`query-lora-qwen25-coder-1p5b-v1`) | `eval-questions_v2-query-lora-qwen25-coder-1p5b-v1-2026-11-29.json` | 33/65 (51%) | 19/26 | 10/18 | 0/12 | 4/9 | 8.8 s | $0.028 |

How cost per 100 questions was computed:

- API model cost: from the run's token counts and PRICES in eval/run.py.
- Our model cost: $0 for the GPU (our model ran on the team's own M1 MacBook; the free Colab/Kaggle T4 also costs $0), plus the answer sentences, which the API model still writes: 30 of 65 answers needed that step, at about $0.00060 each (the API run's average cost per answered question, $0.00095, minus its query step, $0.00035, measured on the 7 exact-zero answers that need no answer step).

Both runs used the same 65 questions (`questions_v2`), the same uploaded `hdfs_demo.log` and the same backend (#192) on 2026-11-29. Our model wrote only the query; the API model wrote the answer sentences in both runs. Our model ran on an M1 MacBook (MPS) through `training/serve_query_model.py`, one question at a time.

**Where our model falls short.** It was trained on 128 pairs from 30 templates, and every one of its 32 validation pairs reused a training template, so its 32/32 validation score (#182) only showed it handles rewordings. This set asks things those templates never covered:

- **Time questions: 0/12.** No training pair asked "when", so it has never written that kind of query. It either says the question is outside the file (6 answers) or replies with text that isn't a query (11 answers across all types).
- **Wrong filters (6 answers):** confident "There are 0 matching log lines." where the right filter would match.
- **Safety held:** 1 query used an aggregation the guard doesn't allow and was rejected, not run. No unsafe query ran.
- On the 30 v1 questions it scored 19/30, against 30/30 for the API model.

**Recommendation (for the team to decide in #154):** keep the API model as the default. Our model is free to run and about 3x cheaper per 100 questions, but it gets half the questions right (51% against 98%) and is slower on a laptop (8.8 s against 4.9 s per answer). It would need training pairs for times, yes/no and lists before it could replace the API model; offer it as the optional "Our fine-tuned model" choice only.

## Fine-tuned question model runs (#151)

Our model writes the OpenSearch query from the app's prompt, as the API model does in the query step. Scores come from `training/score_finetune.py`: each of the 32 validation pairs from #150 is checked against the indexed demo sample. The three columns are output that parses as the app's `GeneratedQuery`, output that passes `guard_query`, and the right answer.

| Date | Run name | Who | Base model | Data | Valid JSON | Passes guard | Right answer | GPU | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-23 | query-lora-qwen25-coder-1p5b-v1 | @stepm01 | `Qwen/Qwen2.5-Coder-1.5B-Instruct`, LoRA r=16, 3 epochs | 128 training pairs | 32/32 (100%) | 32/32 (100%) | 32/32 (100%): aggregation 11/11, count 12/12, lines 6/6, unsupported 3/3 | Free T4, 0.31 h | [idqoxvgb](https://wandb.ai/log-whisperer/logwhisperer/runs/idqoxvgb) | [HF](https://huggingface.co/logwhisperer-models/logwhisperer/tree/main/query-lora-qwen25-coder-1p5b-v1) |

**Read 32/32 with care.** Each validation pair reuses a training template with the same values and only new wording. All 32 of their target queries also appear in the training pairs, and the model wrote 31 of them character for character. So this run shows the model maps reworded questions to the right query and always writes safe, valid JSON. It does not show that the model handles new kinds of questions. The real test is the 65-question evaluation set, which leaves out every pair's question and answer. That run needs our model served in the app (#152) and is compared with the API model in #154.

## GPU spending

Budget cap: **$0 for GPUs** (fine-tuning runs on Kaggle or Colab's free GPUs) and **$5 for API calls** (generating extra training pairs), agreed by the Product Owner on 2026-11-23 in [#137](https://github.com/stepm01/LogWhisperer/issues/137). Record every run here, including free ones.

| Date | Who | Service | Hours | Cost |
|---|---|---|---|---|
| 2026-11-23 | @stepm01 | Free T4 notebook: #151 run `query-lora-qwen25-coder-1p5b-v1` (0.31 h), plus an earlier attempt stopped after 0.18 h and one that failed at startup | 0.5 | $0 |

## Root-cause summary checks

Story 7: summaries from `summarize_block` (#107), rated by hand against each block's lines. Details and the per-block table: [#111](https://github.com/stepm01/LogWhisperer/issues/111).

| Date | Who | Model | Blocks | Result | Cost |
|---|---|---|---|---|---|
| 2026-11-20 | @stepm01 | `claude-haiku-5-5` | 10 flagged blocks from `hdfs_demo.log`, 10 different anomaly patterns | 7 summarized: 6 correct, 1 partly correct; 3 "insufficient evidence": 2 reasonable, 1 missed a WARN line. **Citations:** every cited line number is a real line of its block. **Support:** every claim but one is supported by its cited lines. The exception is block 6: it says the deleted replica was 10.251.123.33's, but the cited "Deleting block" lines don't name a node (an unsupported attribution, hence "partly correct"). At most 4 sentences. | $0.007 |
