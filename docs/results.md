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
| 2026-11-08 | spike17-iforest-tfidf-v2 | @Gantaaa | HDFS / hdfs_v2 | Same Isolation Forest as the v1 row, on the chronological split. Threshold tuned on validation (3.5% anomalous); test is only 1.5% anomalous, which lowers precision (#60) | 0.364 | 0.913 | 0.521 | — | — |
| 2026-11-08 | spike17-unseen-vector-v2 | @Gantaaa | HDFS / hdfs_v2 | Same lookup rule as the v1 row, on the chronological split. Still F1 0.978, so v2 is only slightly harder for it than v1 (#60) | 0.956 | 1.000 | 0.978 | — | — |

## Question answering runs

Score: accuracy on the evaluation questions (see #6).

| Date | Run name | Who | Model | What changed | Accuracy | Avg. time per answer | Cost per 100 questions | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| 2026-11-01 | spike16-haiku-4-5 | @stepm01 | `claude-haiku-4-5` | Spike: question → OpenSearch query, 5 questions only, not the eval set ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.5 s | $0.148 | — | — |
| 2026-11-01 | spike16-haiku-5-5 | @stepm01 | `claude-haiku-5-5` | Same 5 questions ([#16](../spikes/16-llm-query/FINDINGS.md)) | 5/5 | 2.2 s | $0.025 | — | — |

## GPU spending

Budget cap: [agree before Sprint 4]

| Date | Who | Service | Hours | Cost |
|---|---|---|---|---|
| | | | | |
