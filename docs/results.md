# Results

The summary of every training run worth keeping. Full details live in Weights & Biases. How this works: [training/README.md](../training/README.md).

## Current models used by the app

| Task | Run | Split | Test score | Chosen because |
|---|---|---|---|---|
| Anomaly detection | — | — | — | — |
| Question answering | — | — | — | — |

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

**Does the LSTM beat the lookup rule? No, on either split.** On hdfs_v1, test F1 is 0.897 against 0.990 (two more seeds: 0.903 and 0.894). On hdfs_v2 it is 0.840 against 0.978 (two more seeds: 0.809 and 0.853). It is well ahead of Isolation Forest on both (0.686 and 0.521).

- **Where it falls short:** most missed anomalies look normal one step at a time. What's wrong with them is the combination of events in the block, which the lookup rule checks directly and a next-event model only sees indirectly. Its false alarms come from normal blocks whose threads interleave in a less common order (mostly events E25, E21 and E18).
- **hdfs_v2 didn't change the picture.** The chronological split was meant to stop the lookup rule from simply recognising patterns seen in training, but test blocks still repeat them: the rule still finds every anomaly. The LSTM also catches almost all of them (recall 0.996) but flags about 630 of 113,334 normal test blocks (0.6%) against the rule's 77. Because only 1.5% of test blocks are anomalous (3.5% in validation), those false alarms cost a lot of precision.
- **Where it can still win:** blocks whose event pattern never appeared in training. The rule can't score those at all; the LSTM can. Neither split has many, so this needs a dataset with more drift (for example BGL) to show.

## Question answering runs

Score: accuracy on the evaluation questions (see #6).

| Date | Run name | Who | Model | What changed | Accuracy | Avg. time per answer | Cost per 100 questions | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-01 | spike16-haiku-4-5 | @stepm01 | `claude-haiku-4-5` | Spike: question → OpenSearch query, 5 questions only, not the eval set ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.5 s | $0.148 | — | — |
| 2026-11-01 | spike16-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | Same 5 questions ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.2 s | $0.025 | — | — |
| 2026-11-19 | eval-questions_v1-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | First live run of the 30 questions, before US-4-T-8: 10 answers rejected for lacking a supporting line, 1 scorer miss | 19/30 (63%) | 4.5 s | $0.086 | — | — |
| 2026-11-19 | eval-questions_v1-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | US-4-T-8: answer step cites lines that show aggregation results; scorer citation fix | 30/30 (100%) | 3.8 s | $0.080 | — | — |

## Fine-tuned question model runs (#151)

Our model writes the OpenSearch query from the app's prompt, as the API model does in the query step. Scores come from `training/score_finetune.py`: each of the 32 validation pairs from #150 is checked against the indexed demo sample. The three columns are output that parses as the app's `GeneratedQuery`, output that passes `guard_query`, and the right answer.

| Date | Run name | Who | Base model | Data | Valid JSON | Passes guard | Right answer | GPU | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-23 | query-lora-qwen25-coder-1p5b-v1 | @stepm01 | `Qwen/Qwen2.5-Coder-1.5B-Instruct`, LoRA r=16, 3 epochs | 128 training pairs | 32/32 (100%) | 32/32 (100%) | 32/32 (100%): aggregation 11/11, count 12/12, lines 6/6, unsupported 3/3 | Free T4, 0.31 h | [idqoxvgb](https://wandb.ai/log-whisperer/logwhisperer/runs/idqoxvgb) | [HF](https://huggingface.co/logwhisperer-models/logwhisperer/tree/main/query-lora-qwen25-coder-1p5b-v1) |

**Read 32/32 with care.** Each validation pair reuses a training template with the same values and only new wording. All 32 of their target queries also appear in the training pairs, and the model wrote 31 of them character for character. So this run shows the model maps reworded questions to the right query and always writes safe, valid JSON. It does not show that the model handles new kinds of questions. The real test is the 65-question evaluation set, which leaves out every pair's question and answer. That run needs our model served in the app (#152) and is compared with the API model in #154.

## GPU spending

Budget cap: [agree before Sprint 4]

| Date | Who | Service | Hours | Cost |
|---|---|---|---|---|
| 2026-11-23 | @stepm01 | Free T4 notebook: #151 run `query-lora-qwen25-coder-1p5b-v1` (0.31 h), plus an earlier attempt stopped after 0.18 h and one that failed at startup | 0.5 | $0 |
