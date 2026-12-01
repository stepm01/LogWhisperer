# Training models

How we train, share and compare models as a team. Read this before your first training run.

## The short version

Everyone trains from the **same code** on the **same data split**. Each run is a separate experiment. All results go to **one shared dashboard**, model files go to **Hugging Face** (not Git), and the run with the best test score becomes the model the app uses.

```mermaid
flowchart LR
    A[Shared code + config<br/>in this repo] --> B[Your training run<br/>Colab or Kaggle]
    S[Fixed data split<br/>training/splits/] --> B
    B --> C[Scores<br/>Weights & Biases]
    B --> D[Model file<br/>Hugging Face]
    C --> E[docs/results.md<br/>team picks the best]
    D --> E
    E --> F[App loads the<br/>current best model]
```

## One-time setup

Do this once before your first run. It takes about 10 minutes.

1. **Accept the invites** to the W&B team `log-whisperer` and the Hugging Face organization `logwhisperer-models` (check your email). Ask the Product Owner if you didn't get them.
2. **Get your keys:**
   - W&B API key: [wandb.ai/authorize](https://wandb.ai/authorize)
   - Hugging Face token: [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens), type **Write** (or fine-grained with write access to `logwhisperer-models/logwhisperer`)
3. **Make your `.env`** at the repo root and paste the keys into it. The team names are already filled in. `.env` is git-ignored; never commit it.
   ```bash
   cp .env.example .env
   ```
4. **Install the training tools** (Python 3.11+):
   ```bash
   python3 -m venv training/.venv
   training/.venv/bin/pip install -r training/requirements.txt
   ```
5. **Check that it works.** This logs a tiny test run to W&B and uploads `setup-checks/<your HF name>.txt` to the model repo, then prints both links:
   ```bash
   training/.venv/bin/python training/check_setup.py
   ```
   If something is wrong, it says which key or invite to check.

**On Colab or Kaggle:** there's no `.env`. Add the same four values as notebook secrets (the key icon in Colab, *Add-ons → Secrets* in Kaggle), then set them as environment variables at the top of the notebook:

```python
import os
from google.colab import userdata  # Kaggle: from kaggle_secrets import UserSecretsClient
for name in ("WANDB_API_KEY", "WANDB_ENTITY", "HF_TOKEN", "HF_REPO"):
    os.environ[name] = userdata.get(name)
```

## Step by step: running an experiment

1. **Make a branch**, for example `train/lstm-window-20`.
2. **Copy the config template:** `cp training/configs/example.yaml training/configs/lstm_window20.yaml`. Change only what you're testing and give the run a unique `run_name`.
3. **Run training** with one command (the script is built in #17 and #3):
   `python training/train.py --config training/configs/lstm_window20.yaml`
4. **The run logs itself** to our Weights & Biases project: settings, code version, and scores.
5. **Upload the model file** to our private Hugging Face repo, named after the run.
6. **Add a row to [`docs/results.md`](../docs/results.md)** with the scores and both links.
7. **Open a pull request** with your config and results row. Teammates review it like any other code.

## The anomaly model (DeepLog-style LSTM, #61)

```bash
# data: HDFS_v1.zip from https://zenodo.org/records/8196385 in data/raw/ (unzipping is optional)
training/.venv/bin/python training/train.py --config training/configs/deeplog_hdfs_v1.yaml   # random split
training/.venv/bin/python training/train.py --config training/configs/deeplog_hdfs_v2.yaml   # chronological split (#60)
```

- **What it learns:** for each HDFS block, the ordered list of its log events (the Loghub event ID the app's parser gives each line, #59). An LSTM reads the last 10 events and predicts the next one, including an END event when the block stops. It trains on normal blocks only.
- **How it flags:** a block is flagged if any of its actual events isn't among the model's top *k* guesses. *k* is chosen on validation and saved with the model.
- **Splits:** `hdfs_v1` is recomputed from each block ID. `hdfs_v2` is rebuilt by `training/splits/hdfs_v2.py` from each block's first log line (one more 3-minute pass, also cached). Both are checked against the committed checksums before training.
- **Speed:** the first run parses all 11.2M lines with the app's own parser (about 3 minutes) and caches them in `data/processed/`. After that, training takes about a minute on an Apple M-series GPU or a Colab GPU, because the 6.9M training windows contain only about 29k distinct ones.
- **Output:** `data/processed/models/<run_name>/` holds `model.pt` (weights) and `model.json` (settings, event IDs, *k*, scores). The run uploads that folder to Hugging Face under the run name. Use `--no-upload` to skip that.
- **No keys yet?** It still runs: W&B logs offline (sync later with `wandb sync`), and the upload is skipped.
- Code: `train.py` (the run), `hdfs.py` (data and splits), `deeplog.py` (the model). Tests: `training/.venv/bin/pytest training/tests`.

## The BGL detector (#144)

```bash
# data: BGL.zip in data/raw/BGL/ and unzipped (scripts/README.md)
python training/bgl.py                              # once: parse, cache units (about 2 minutes); bgl_v1.json is committed
python training/export_bgl_lookup_model.py          # lookup rule, validation scores, models/bgl_lookup.json
python training/export_bgl_lookup_model.py --test   # adds the test scores: run once, for the recorded numbers
```

- **Units:** every node within a 100,000-line piece of `BGL.log`, built with the app's own BGL parser and B1–B120 event IDs (#142), so each unit's events are exactly what the backend scores for that node in an upload. A unit is anomalous when any of its lines has a label other than `-`.
- **Model:** the same lookup rule the backend runs for HDFS: flag a unit whose event-count vector no normal training unit had. The file (`lookup-rule-bgl-v1`) loads with `LookupRuleModel.load(path, BglEventMatcher().event_ids)`. It goes to Hugging Face under `lookup-rule-bgl-v1/`, never Git.
- **Result:** see `docs/results.md`. On BGL the rule catches almost every anomaly but raises many false alarms, because new kinds of normal messages appear after the training period.

## Training pairs for our question model (#150)

Story 10 fine-tunes a small open model to write the OpenSearch queries that the API model writes today (#151). No public set of question → query pairs exists for these logs, so `training/pairs.py` builds and checks them:

```bash
pip install -r backend/requirements.txt   # the script reuses the app's prompt, guard and parser
docker compose up -d opensearch
python training/pairs.py                  # writes training/pairs/
```

- **Where pairs come from:** hand-written question templates (counts, lists of lines, breakdowns, and questions the logs can't answer), filled with values from `data/samples/hdfs_demo.log`. Each template has five phrasings.
- **How they're checked:**
  - Each answer comes from scanning the sample directly, never from OpenSearch or a model.
  - Each query must pass the app's `guard_query`. It's then run on OpenSearch against the indexed sample, and the pair is kept only if the result matches the scan.
  - The indexed copy is deleted afterwards.
- **What's left out:** anything that repeats the evaluation set (`eval/questions_v*.jsonl`) or a prompt example: the same words, the same answer, the same block or the same query. Otherwise #154's comparison would be inflated. `report.json` lists every excluded or dropped pair and why.
- **Format:** one JSON line per pair. `messages` holds the app's system prompt, the same user message the app sends, and the target answer, which has the fields of `GeneratedQuery`. Each template's last phrasing goes to `validation.jsonl` and the rest to `train.jsonl`, so validation uses wording the model hasn't seen.
- **Same sample, same files:** rerunning gives byte-identical pair files. The command stops with exit code 1 and writes nothing if the sample's SHA-256 is wrong, OpenSearch can't be reached, or fewer than 100 pairs are verified.
- **Not yet:** more pairs written by the API model and checked the same way (decision §6). The budget cap for these API calls is $5 (#137).

## Fine-tuning the question model (#151)

Story 10 trains a small open model (`Qwen/Qwen2.5-Coder-1.5B-Instruct`) with LoRA to write the OpenSearch queries the API model writes today, using the pairs above. It runs on a free Kaggle or Colab T4 GPU. Our GitHub repo is private, so the notebook gets the script, config and pairs from the team's private Hugging Face repo.

1. **Upload the bundle** (laptop, `HF_TOKEN` in `.env`):
   ```bash
   python training/finetune.py bundle --config training/configs/query_lora_qwen25_coder_1p5b.yaml
   ```
   It uploads `finetune.py`, the config, `requirements-finetune.txt` and the two pair files to `bundles/<run_name>/`.
2. **Train** with `training/kaggle_finetune.ipynb` on Kaggle (or Colab):
   - Upload the notebook to Kaggle.
   - Turn on a T4 GPU and Internet.
   - Add `HF_TOKEN` and `WANDB_API_KEY` as notebook secrets.
   - Run all cells; one run takes about 15–30 minutes.
   - Only the answer part of each pair is learned; the prompt is masked.
   - The run logs to W&B, then uploads `<run_name>/` to Hugging Face. That folder holds the adapter, `predictions.jsonl` (the model's answers to the 32 validation questions) and `metrics.json` (losses, GPU name, GPU hours).
3. **Score** (laptop, OpenSearch running):
   ```bash
   python training/score_finetune.py --run query-lora-qwen25-coder-1p5b-v1
   ```
   Each answer is checked the way `pairs.py` checks a pair. It reports three rates, overall and per answer type:
   - valid JSON;
   - passes `guard_query`;
   - right answer.

   It writes `training/results/<run_name>_validation.json`. Record the rates and GPU hours in `docs/results.md`.

`requirements-finetune.txt` is only for the GPU notebook; CI and the tests don't need it.

## FAQ

### Do we train on top of each other's models?

No. Every run starts fresh from the shared code and data. If person B trained on top of person A's model:

- you couldn't tell whether B's change helped or A's head start did
- one bad run would spoil every run after it
- B would have to wait for A to finish

Separate runs mean everyone can work at the same time, and the comparison is fair.

### Is it ever OK to start from an existing model?

Two cases:

- **Fine-tuning the language model (#10).** You start from a public pretrained model (for example from Hugging Face), not from a teammate's run. Every fine-tuning run starts from the same base.
- **A run crashed halfway.** Resume it from its own saved checkpoint, using the same config.

### What is the "split" and why can't I change it?

We divide each dataset into **train**, **validation** and **test** parts once, with a fixed random seed, and save the list in `training/splits/` (for example `hdfs_v1.json`).

- **Train:** the model learns from it.
- **Validation:** you use it to tune settings.
- **Test:** used only for the final score. **Never train or tune on it.**

If people used different splits, their scores wouldn't be comparable. If we ever need a new split, it gets a new version name (`hdfs_v2.json`) and old results stay tied to `v1`.

### Why don't model files go in Git?

Git is built for code, not big binary files. Model files can be hundreds of megabytes, and every version would stay in the repo's history forever and slow everyone down. Hugging Face model repos are made for this, keep versions, and can be private. `.gitignore` already blocks common model file types.

### Where do I see everyone's results?

- **Weights & Biases:** every run, with charts, settings and scores, side by side.
- **[`docs/results.md`](../docs/results.md):** the short summary table, plus which model is currently used by the app.

### How do we choose the model the app uses?

The best score **on the test set of the same split** wins. For anomaly detection that's F1; for question answering it's accuracy on our evaluation questions. When two models are close and one is much slower or more expensive, the Product Owner makes the call and writes down why in `docs/results.md`.

### Two of us want to try different ideas on the same model. How?

Each of you makes your own config and runs it separately. The test score decides. That's the point of the setup.

### Who trains what?

Suggested split (the team confirms in sprint planning):

- **Anomaly detector** (#3, #8): one person
- **Fine-tuning the query model** (#10): another person

### What computer should I train on?

| Job | Where | Why |
|---|---|---|
| Anomaly detector (baseline, small sequence models) | Google Colab or Kaggle (free) | Small models; minutes to train |
| Fine-tuning the question model (#151) | Kaggle (preferred) or Google Colab (free) | A ~1.5B model with LoRA fits a free T4 GPU; one run takes well under an hour |

As far as we know, Kaggle gives about 30 free GPU hours per week and Colab's free GPU sessions can disconnect. Check current limits. We don't rent GPUs: the budget cap is $0 for GPUs and $5 for API calls (#137).

### Rules for free GPU notebooks

- **Upload the model to Hugging Face before the session ends.** Kaggle and Colab delete a session's files when it stops.
- **Stay inside the team budget.** Record every run, with its GPU hours, in `docs/results.md`, even though the GPU is free.
- **Never put API keys in code or configs.** Use environment variables or a `.env` file, which is git-ignored.

### My run's score doesn't match someone else's. Why?

Check, in order: same split file? Same seed? Same code version (Weights & Biases records it)? Same config? Small differences between GPUs are normal; big ones mean one of those four is different.

### Where do API keys and tokens go?

In a `.env` file on your own machine or in Colab secrets. Never commit them. If a key gets committed by accident, tell the team and revoke it immediately; deleting the file doesn't remove it from Git history.
