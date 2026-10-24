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

## Question answering runs

Score: accuracy on the evaluation questions (see #6).

| Date | Run name | Who | Model | What changed | Accuracy | Avg. time per answer | Cost per 100 questions | W&B | Model |
|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | |

## GPU spending

Budget cap: [agree before Sprint 4]

| Date | Who | Service | Hours | Cost |
|---|---|---|---|---|
| | | | | |
