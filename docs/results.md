# Results

The summary of every training run worth keeping. Full details live in Weights & Biases. How this works: [training/README.md](../training/README.md).

## Current models used by the app

| Task | Run | Split | Test score | Chosen because |
|---|---|---|---|---|
| Anomaly detection | spike17-unseen-vector, spike17-unseen-vector-v2 | hdfs_v1, hdfs_v2 | F1 0.990 / 0.978 | Best test F1 on both splits; the DeepLog-style LSTM scores lower (0.897 / 0.840) |
| Question answering | eval-questions_v2-claude-haiku-5-5-2026-11-20 | questions_v2 | 61/65 (93.8%) | The app's configured model (`LLM_MODEL`); 30/30 on questions_v1, above Story 4's target of 28 |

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

**Does the LSTM beat the lookup rule? No, on either split.** On hdfs_v1, test F1 is 0.897 against 0.990 (two more seeds: 0.903 and 0.894). On hdfs_v2 it is 0.840 against 0.978 (two more seeds: 0.809 and 0.853). It is well ahead of Isolation Forest on both (0.686 and 0.521).

- **Where it falls short:** most missed anomalies look normal one step at a time. What's wrong with them is the combination of events in the block, which the lookup rule checks directly and a next-event model only sees indirectly. Its false alarms come from normal blocks whose threads interleave in a less common order (mostly events E25, E21 and E18).
- **hdfs_v2 didn't change the picture.** The chronological split was meant to stop the lookup rule from simply recognising patterns seen in training, but test blocks still repeat them: the rule still finds every anomaly. The LSTM also catches almost all of them (recall 0.996) but flags about 630 of 113,334 normal test blocks (0.6%) against the rule's 77. Because only 1.5% of test blocks are anomalous (3.5% in validation), those false alarms cost a lot of precision.
- **Where it can still win:** blocks whose event pattern never appeared in training. The rule can't score those at all; the LSTM can. Neither split has many, so this needs a dataset with more drift (for example BGL) to show.

**On BGL the lookup rule finds almost every anomaly but drowns it in false alarms** (test F1 0.107: 9,308 of 9,328 anomalous units found, but 155,855 of 159,640 normal units flagged).

- **Why:** BGL changes over time. In validation, 50,102 of the 57,891 false alarms contain one event, B70 (`iar <*> dear <*>`, a register dump logged at INFO level). It first appears in August 2005, after the training period, so no normal training unit has it. A rule that flags anything unseen can't tell a new kind of normal message from a failure. Checking which events appear instead of how often doesn't help (validation F1 0.324).
- **On the demo file** (`bgl_demo.log`, inside the test period but chosen for having many alerts): 4,894 of 7,047 nodes are flagged and 3,604 of those are truly anomalous (precision 0.74, recall 0.997). So flagged nodes in the demo are mostly real, but this is not the test score.
- **What would do better:** a model that can judge events it hasn't seen, such as DeepLog (#61) or one that ignores INFO-level events, trained on the same split. That is follow-up work.

## Question answering runs

Score: accuracy on the evaluation questions (see #6).

| Date | Run name | Who | Model | What changed | Accuracy | Avg. time per answer | Cost per 100 questions | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-01 | spike16-haiku-4-5 | @stepm01 | `claude-haiku-4-5` | Spike: question → OpenSearch query, 5 questions only, not the eval set ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.5 s | $0.148 | — | — |
| 2026-11-01 | spike16-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | Same 5 questions ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.2 s | $0.025 | — | — |
| 2026-11-19 | eval-questions_v1-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | First live run of the 30 questions, before US-4-T-8: 10 answers rejected for lacking a supporting line, 1 scorer miss | 19/30 (63%) | 4.5 s | $0.086 | — | — |
| 2026-11-19 | eval-questions_v1-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | US-4-T-8: answer step cites lines that show aggregation results; scorer citation fix | 30/30 (100%) | 3.8 s | $0.080 | — | — |
| 2026-11-20 | eval-questions_v2-claude-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | Sprint 4 run on the 65-question set (after US-4-T-8) | 61/65 (94%) | 4.0 s | $0.089 | — | — |

## GPU spending

Budget cap: [agree before Sprint 4]

| Date | Who | Service | Hours | Cost |
|---|---|---|---|---|
| | | | | |

## Root-cause summary checks

Story 7: summaries from `summarize_block` (#107), rated by hand against each block's lines. Details and the per-block table: [#111](https://github.com/stepm01/LogWhisperer/issues/111).

| Date | Who | Model | Blocks | Result | Cost |
|---|---|---|---|---|---|
| 2026-11-20 | @stepm01 | `claude-haiku-5-5` | 10 flagged blocks from `hdfs_demo.log`, 10 different anomaly patterns | 7 summarized: 6 correct, 1 partly correct; 3 "insufficient evidence": 2 reasonable, 1 missed a WARN line. **Citations:** every cited line number is a real line of its block. **Support:** every claim but one is supported by its cited lines. The exception is block 6: it says the deleted replica was 10.251.123.33's, but the cited "Deleting block" lines don't name a node (an unsupported attribution, hence "partly correct"). At most 4 sentences. | $0.007 |
