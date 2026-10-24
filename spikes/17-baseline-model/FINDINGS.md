# Spike 4 (#17): baseline anomaly detector on HDFS

**Question:** can we train an anomaly detector on labelled HDFS data and score it, as the baseline the Sprint 2 sequence model (#3) has to beat?

**Answer:** yes. Isolation Forest gets **test F1 0.686** (precision 0.843, recall 0.578). A simple lookup rule gets **0.990** on the same split, though, so 0.686 is the wrong bar for the Sprint 2 model (see Recommendation).

## What I did

- **Data:** Loghub HDFS_v1 from [Zenodo](https://zenodo.org/records/8196385): `HDFS.log` (11,175,629 lines) and `preprocessed/anomaly_label.csv` (575,061 blocks, 16,838 anomalies, 2.9%).
- **Parsing:** every line goes through the app's own `parse_line` (`backend/app/parsing`). Each message is mapped to one of Loghub's 29 event templates (`preprocessed/HDFS.log_templates.csv`). A line counts for every block ID it mentions.
- **Features:** one event-count vector per block (29 columns), raw or TF-IDF weighted.
- **Split:** `training/splits/hdfs_v1.json` assigns each block from a seeded hash of its ID (seed 42): 60% train, 20% validation, 20% test. The file holds the method, counts and a checksum per part instead of 575k IDs (about 15 MB).
- **Model:** scikit-learn `IsolationForest` (200 trees, seed 42) in 4 variants. Each is scored with two thresholds:
  - **default:** scikit-learn's own cut-off;
  - **tuned:** the cut-off with the best F1 on validation, which uses the validation labels.

  The winner is picked on validation F1. Test is only used for reporting.

## Results

**Parser check:** 0 lines unparsed and 0 lines without a template. Our per-block event counts match Loghub's `Event_occurrence_matrix.csv` **exactly for all 575,061 blocks**. Parsing and counting 11.2M lines takes about 4 minutes on an M1 laptop.

| Variant | Threshold | Val F1 | Test P | Test R | Test F1 |
|---|---|---|---|---|---|
| counts | default | 0.402 | 0.250 | 0.893 | 0.390 |
| counts | tuned | 0.681 | 0.836 | 0.577 | 0.683 |
| counts, normal blocks only | tuned | 0.111 | 0.057 | 0.952 | 0.107 |
| **tf-idf** | **tuned** | **0.683** | **0.843** | **0.578** | **0.686** |
| tf-idf, normal blocks only | tuned | 0.113 | 0.097 | 0.129 | 0.110 |
| _Sanity check: flag any count vector no normal training block had_ | — | 0.989 | 0.995 | 0.985 | 0.990 |

The full numbers, including the default thresholds of the normal-only variants, are in `results.json`.

**Observations:**

- **The data is very repetitive.** The 558k normal blocks have only 212 distinct count vectors, and the anomalies have 386. Only 9 vectors appear in both classes. This is why a lookup rule nearly solves the random split.
- **Training only on normal blocks makes Isolation Forest much worse** (F1 about 0.11). A likely reason is that about 37% of anomalous blocks are just shorter than normal ones. Those blocks sit inside the normal value ranges that the trees split on, so they don't get isolated. I didn't dig further within the time box.
- **TF-IDF vs raw counts** made almost no difference (0.686 vs 0.683).
- **The default threshold** flags far too much (precision 0.25), so we need a tuned cut-off in the app.

## Recommendation

1. **Raise the bar for Sprint 2.** The DeepLog-style LSTM should be compared with the 0.990 lookup rule, not with Isolation Forest's 0.686. "Beats Isolation Forest" would be true of almost anything on this split. Report both numbers in `docs/results.md`.
2. **Decide on a harder split before the LSTM trains.** On a random split, test blocks mostly repeat patterns seen in training. Published work finds that training on earlier blocks and testing on later ones gives lower, more realistic scores. I suggest adding `hdfs_v2.json` (chronological) next to `hdfs_v1.json` and reporting both. The decision belongs in Sprint 2 planning, because the LSTM must use the same split.
3. **Treat Isolation Forest as the "no labels" fallback,** not the model the app uses. It's fast (seconds to train) and needs no labels, but it misses about 40% of anomalies.
4. **Move template matching into the backend for Story 3.** Turning messages into event IDs (the `EventMatcher` here) reproduces Loghub's events exactly, and the app needs it for every uploaded file. A good home would be `backend/app/parsing/` (Andre's area), with an `event_id` field added to `ParsedLine`/`LogLine`. That changes the AGENTS.md contract, so it needs team agreement.
5. **Not done in the spike:** no Weights & Biases logging and no Hugging Face upload, because the team accounts aren't set up yet. No model file is saved; the model retrains in seconds from the cached counts.

## How to run it

```bash
# data: unzip HDFS_v1.zip from the Zenodo link above into data/raw/HDFS_v1/
cd spikes/17-baseline-model
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python baseline.py   # ~4 min the first time; later runs reuse data/processed/
.venv/bin/pytest -q
```

In Colab: clone the repo, download and unzip the data into `data/raw/HDFS_v1/`, run `pip install -r spikes/17-baseline-model/requirements.txt`, then `python spikes/17-baseline-model/baseline.py`.
