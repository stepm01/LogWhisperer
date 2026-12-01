# Decisions

Why LogWhisperer is built the way it is. Read this before proposing a different tool or approach, and add a new entry when the team decides something that changes the plan.

**Status** values: **Decided** (team agreed), **Proposed** (Product Owner's plan, waiting for a spike or team confirmation), **Future** (not part of this quarter).

Contracts (data shapes, API) live in [`AGENTS.md`](../AGENTS.md); this file explains the reasons behind the bigger choices.

---

## 1. Product scope and MVP · Decided

**Decision:** The MVP is the five must-have stories (#1–#5): upload logs, browse and filter them, see unusual activity flagged, ask a plain-English question with the supporting log lines shown, and see errors over time.

**Out of scope this quarter:** live log streaming, user accounts, alerting.

**Why:** Four two-week sprints is about eight weeks of real work. A small product that works end to end and is measured beats a large one that half works.

**Cut order if we run short:** Story 10 (fine-tuned model) first, then Story 9 (custom charts).

## 2. Data: Loghub HDFS, then BGL · Decided

**Decision:** Use public datasets from [Loghub](https://github.com/logpai/loghub): **HDFS** (Hadoop file system logs, anomalies labeled per block ID) as the main dataset, and **BGL** (Blue Gene/L supercomputer logs) in Sprint 4 to test a second format.

**Why:** Real logs with expert labels let us measure accuracy instead of guessing. Both are standard benchmarks, so we can compare against published results.

## 3. Parsing: regex field parser; Drain only on messages · Decided

**Decision:** Split each HDFS line into fields (timestamp, pid, level, component, message) with a deterministic regex parser (#24). Drain may be used later on the `message` field only, after masking block IDs, IP addresses and paths.

**Why:** Spike #15 showed that Drain3 on whole raw lines merged unrelated events, because the shared timestamp/pid/component tokens made different lines look alike. It also split one event type into several templates based on wording. Full details: `spikes/15-drain/FINDINGS.md`.

## 4. Storage and search: OpenSearch · Decided

**Decision:** Store logs in OpenSearch (index `logs`, mapping in `AGENTS.md`).

**Why:**
- Built for logs: fast keyword search over millions of lines, plus filters by time and level.
- Aggregations ("errors per minute") power the charts in Story 5 with one query.
- Its query language is structured JSON, a clear target for the LLM in Story 4.
- Free and open source (the open fork of Elasticsearch), and close to what companies use, so the skill transfers.

**Alternatives considered:**
- **Postgres** would work at our scale, but full-text search and time bucketing take more manual work.
- **Elasticsearch** is nearly identical, but its license is less open.

**Cost:** one more technology to learn, which is why Spike #14 exists.

## 5. Anomaly detection: baseline first, then a sequence model · Proposed

**Decision:**
1. **Baseline (Spike #17):** group HDFS events by block ID, turn each block into an event-count vector, and train an **Isolation Forest** (scikit-learn).
2. **Main model (Story 3, Sprint 2):** a **DeepLog-style LSTM** (PyTorch). It learns normal event sequences and flags an event when it isn't among the model's top predictions for what comes next.
3. **Generalization (Story 8, Sprint 4):** run the same pipeline on BGL.

**Why:** The baseline trains in seconds and gives a score to beat. DeepLog is a well-known published method with HDFS as its standard benchmark, so our F1 has a meaningful comparison. Both are small enough for free Colab or Kaggle GPUs, or even a CPU.

**Metric:** precision, recall and F1 on a held-out test split (see `training/README.md`).

## 6. Language models · Proposed (confirmed by Spike #16)

**Decision:**

| Job | Model | Why |
|---|---|---|
| Question → OpenSearch query (Story 4) | **Claude Haiku 5.5** (`LLM_MODEL`, default `claude-haiku-5-5`) | Called on every question. In Spike #16 it matched Haiku 4.5's accuracy (5/5) at about 6× lower cost and wrote the more precise query on the hardest question; the evaluation set (#66, #70) will confirm it |
| Root-cause summaries (Story 7) | **Claude Haiku 5.5** (the same `LLM_MODEL` as questions); move to **Claude Sonnet 5.5** only if the hand check (US-7-T-5) shows Haiku isn't good enough | Pay for a bigger model only with evidence. Summaries are checked in code: every sentence must cite lines that were sent |
| Stretch (Story 10) | A small open coding model (~1.5B parameters, e.g. Qwen2.5-Coder-1.5B), fine-tuned with LoRA | Test whether a free model can replace the paid API |

**Rules:**
- Send the model the index mapping, the question, and search results only. Never send whole raw log files.
- Check current API pricing and newer small open models before committing; both change often.
- API keys live in `.env` and are never committed.

**Fine-tuning data (Story 10):** no public dataset of question → OpenSearch query pairs exists for these logs. Plan: write about 100 pairs by hand, generate more with an LLM, run every generated query, and keep only the ones that return the correct answer.

## 7. Evaluation set · Decided

**Decision:** Hand-written questions with verified answers: the first 30 in Sprint 2, growing to 100+ by Sprint 3. Every model change is scored on it, and results go in `docs/results.md`.

**Why:** The biggest product risk is answers that look right but aren't. A fixed, checked question set is the only honest way to measure that.

## 8. Training workflow and compute · Decided

**Decision:**
- Everyone trains from the same code and the same fixed data splits. Each run is a separate experiment; nobody trains on top of a teammate's model.
- Scores go to Weights & Biases. Model files go to a private Hugging Face repo, never Git.
- **Compute:** Colab or Kaggle (free) for anomaly models and for the Sprint 4 fine-tuning (#151). A ~1.5B model with LoRA fits a free T4 GPU, so there is no need to pay for one. Budget cap: $0 for GPUs and $5 for API calls (Product Owner, 2026-11-23, #137; this replaces the earlier plan to rent RunPod).

**Why:** Separate runs on fixed splits make results comparable and let people work in parallel. Full guide: [`training/README.md`](../training/README.md).

## 9. How it would scale · Future (not built this quarter)

For the class, one machine is enough. If real teams used it:

1. **More logs:** an OpenSearch cluster with shards across machines, one index per day, and automatic deletion of old indices.
2. **Uploads:** a queue (e.g. Kafka or Redis) with background workers that parse and bulk-index; add workers as volume grows.
3. **Anomaly model:** small and CPU-friendly; run more copies.
4. **LLM cost:** the real bottleneck. Cache repeated questions, send only search results, and at high volume self-host the fine-tuned model.
5. **Backend:** stateless FastAPI containers behind a load balancer; managed services (e.g. Amazon OpenSearch Service) instead of running servers ourselves.

## 10. Process · Decided

- **Scrum:** four two-week sprints, one release. Stepan is Product Owner for the whole project. Scrum Masters: Gantamir (Sprint 1), Andre (2), Austin (3), Stanley (4).
- **Backlog:** GitHub issues, named `Sprint N · Type – Title` (rules in `AGENTS.md`).
- **Board columns:** To-do → Sprint N → In Progress → In Review → Done.
- **Reviews:** every pull request needs a teammate's approval before merge, including the Product Owner's.
- **Single source of truth:** `AGENTS.md` for contracts and rules, this file for reasons, `docs/results.md` for numbers.
