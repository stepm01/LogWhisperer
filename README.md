<p align="center">
  <img src="docs/logo.svg" width="96" alt="LogWhisperer logo">
</p>

<h1 align="center">LogWhisperer</h1>

<p align="center"><b>Ask your logs what went wrong.</b></p>

<p align="center">CSE 115A · Introduction to Software Engineering · UC Santa Cruz · Fall 2026</p>

---

## The problem

When a large system breaks, engineers dig through millions of lines of log files to find out why. It is slow, and the one line that matters is easy to miss.

## What LogWhisperer does

A web app where you upload system logs and it:

1. **Finds the weird stuff.** A model we train ourselves flags unusual log activity.
2. **Answers questions in plain English.** Ask *"what errors happened between 2 and 3 pm?"* and get an answer, with the log lines that prove it.
3. **Shows it on a dashboard.** Charts of what went wrong and when.

## How it works

```mermaid
flowchart LR
    A[Log file upload] --> B[Parser<br/>raw lines to templates]
    B --> C[(OpenSearch<br/>log store)]
    C --> D[Anomaly detector<br/>trained model]
    C --> E[Query agent<br/>question to search]
    D --> F[Dashboard]
    E --> F
    U[Engineer asks a question] --> E
```

- **Parser:** groups raw log lines into templates so they can be searched and counted.
- **Anomaly detector:** a baseline model first, then a trained sequence model, scored on labeled data.
- **Query agent:** an LLM turns a plain-English question into an OpenSearch query and cites the log lines it used.
- **Dashboard:** log browser, filters, charts over time, and the question box.

## Data

We use real, public log datasets from [Loghub](https://github.com/logpai/loghub):

- **HDFS:** logs from a Hadoop file system, with failures labeled by experts.
- **BGL:** logs from the Blue Gene/L supercomputer, used to test whether our model works on a second format.

## How we measure it

Every claim about LogWhisperer comes with a number:

- **Anomaly detection:** precision, recall and F1 on a held-out test set, compared with published baselines.
- **Question answering:** accuracy on a hand-written set of 100+ questions with verified answers.
- **Stretch goal:** a small open model fine-tuned to write the queries, compared with a commercial API on accuracy, speed and cost.

Results are updated at the end of every sprint in [`docs/results.md`](docs/results.md).

**Training a model?** Read [`training/README.md`](training/README.md) first. It explains how we share code, data splits, results and model files, with an FAQ.

## Team

| Name | GitHub | Scrum role | Focus area |
|---|---|---|---|
| Stepan | [@stepm01](https://github.com/stepm01) | Product Owner | Product, ML |
| Gantamir | [@Gantaaa](https://github.com/Gantaaa) | Scrum Master, Sprint 1 | Setup, Docker, CI, anomaly scoring, ask endpoint, BGL scoring |
| Andre | [@Andre-831](https://github.com/Andre-831) | Scrum Master, Sprint 2 | Backend skeleton, parsing, upload, BGL parser, summaries |
| Austin | [@austinlien](https://github.com/austinlien) | Scrum Master, Sprint 3 | OpenSearch, logs endpoint, timeline, event matching, release |
| Stanley | [@stanleys12](https://github.com/stanleys12) | Scrum Master, Sprint 4 | Frontend, LSTM, evaluation runner, training pairs, model comparison |

## How we work

We follow Scrum, as taught in CSE 115A:

- **Four two-week sprints**, one release at the end of the quarter.
- **Product backlog:** GitHub issues labeled `user-story`, prioritized `must` / `should` / `could` / `wont`.
- **Sprint plan:** issues labeled `sprint-1` to `sprint-4`, tracked on the Scrum board (To Do / In Progress / Done, plus `blocked`).
- **Three stand-ups a week**, face to face.
- **Every change goes through a reviewed pull request.** The PR template holds our Definition of Done.
- **Team rules:** `docs/working-agreements.md` (being written in Sprint 1, see #13).

## Roadmap and release

| Sprint | Goal | Stories | Outcome |
|---|---|---|---|
| 1 | Upload, browse and filter logs, plus project setup | #1, #2 | Accepted |
| 2 | Flag unusual logs and answer plain-English questions | #3, #4 | Groundwork; stories finished in Sprint 3 |
| 3 | Finish detection and answers, then the timeline | #3, #4, #5, #6, #7 | #3 and #4 accepted; #5–#7 finished in Sprint 4 |
| 4 | Second log format, custom charts, fine-tuned model; release | #5–#10 | #5–#10 accepted |

**v1.0 was released on December 2, 2026** ([GitHub release](https://github.com/stepm01/LogWhisperer/releases/tag/v1.0), tag `v1.0` on `2cbd96e`). Release documents:

- [Release summary](docs/release-summary.md): stories and acceptance criteria, known problems, product backlog
- [Release notes](docs/release-notes.md) and [release plan](docs/release-plan.md)
- [User guide](docs/user-guide.md) and [demo script](docs/demo.md)
- [Test plan](docs/test-plan.md) and [test report](docs/test-report.md)
- Sprint plans and reports: [1](docs/sprints/sprint-1.md), [2](docs/sprints/sprint-2.md), [3](docs/sprints/sprint-3.md), [4](docs/sprints/sprint-4.md); [working agreements](docs/working-agreements.md) (Definition of Done, code style)

**Out of scope for this release:** live streaming logs, user accounts, alerting.

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python, FastAPI |
| Storage and search | OpenSearch |
| Machine learning | PyTorch, scikit-learn, Google Colab |
| Language model | LLM API, plus a fine-tuned open model (stretch) |
| Frontend | React |
| Tooling | Docker Compose, GitHub Actions |

## Getting started

You need [Docker Desktop](https://docs.docker.com/desktop/) (or Docker Engine with the Compose plugin). Python and Node run inside the containers. Uploading a log also needs the anomaly model file (see below); browsing and filtering work without it.

```bash
git clone https://github.com/stepm01/LogWhisperer.git
cd LogWhisperer
docker compose up
```

The first run pulls images and installs dependencies, so it takes a few minutes. Later runs start in seconds. OpenSearch has to report healthy before the backend starts, which adds about 25 seconds.

Once it is up:

| What | Where |
|---|---|
| Frontend | <http://localhost:5173> |
| Backend API | <http://localhost:8000> |
| API docs | <http://localhost:8000/docs> |
| Health check | <http://localhost:8000/api/health> |
| OpenSearch | <http://localhost:9200> |

Source is bind-mounted, so edits on your machine reload automatically in the container. You do not need to rebuild to see a change.

Useful commands:

```bash
docker compose up -d        # start in the background
docker compose logs -f      # follow logs (add a service name to narrow)
docker compose ps           # what is running, and health status
docker compose down         # stop, keeping indexed data
docker compose down -v      # stop and delete indexed data
docker compose build        # rebuild after changing a dependency
```

**After adding a dependency** to `backend/requirements.txt` or `frontend/package.json`, run `docker compose build` — dependencies are installed into the image, not the bind mount.

**Frontend exits with "Cannot find package" after pulling?** The `frontend-node-modules` volume keeps the dependencies from when it was first created, even after a rebuild. Refresh it with `docker compose run --rm --no-deps frontend npm ci`, then `docker compose up -d frontend`.

**Ports 5173, 8000 or 9200 already in use?** Stop whatever is holding them, or change the host side of the mapping in `docker-compose.yml` (the `"127.0.0.1:8000:8000"` form is `host:container`, so edit the first number only).

### Create the anomaly model (needed before your first upload)

Uploads score every block for unusual activity, using a small model file that is not in Git (`models/` is git-ignored). Without it, `POST /api/logs/upload` returns `500 "The anomaly model is not available."`. The file is built from the HDFS dataset on your machine, once. Run this on the host (not in Docker), from the repository root, with Python 3.11+:

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r training/requirements.txt -r spikes/17-baseline-model/requirements.txt
```

Then download `HDFS_v1.zip` from [Loghub on Zenodo](https://zenodo.org/records/8196385) (about 1.5 GB) and unzip it into `data/raw/HDFS_v1/`, so that `data/raw/HDFS_v1/HDFS.log` and `data/raw/HDFS_v1/preprocessed/anomaly_label.csv` exist. Then:

```bash
python training/export_lookup_model.py   # writes models/baseline_lookup.json (a few minutes the first time)
```

Docker Compose mounts `./models` into the backend, so no restart is needed: the next upload loads the file. Without Docker, a relative `MODEL_PATH` is read from the repository root, so the default works from any directory; set an absolute path to use another file. BGL log files are scored with a second model file, `models/bgl_lookup.json` (`BGL_MODEL_PATH`), made by `python training/export_bgl_lookup_model.py` (from #183, US-8-T-3); a BGL upload returns the same "anomaly model is not available" error until it exists, and HDFS uploads don't need it.

### Ask questions (needs a Claude API key)

The question box calls the Claude API, so it needs your own key. Docker Compose reads it from `.env`, which Git ignores:

```bash
cp .env.example .env     # then set ANTHROPIC_API_KEY=... in .env
docker compose up        # or `docker compose up -d --force-recreate backend` if it is already running
```

`LLM_MODEL` is optional; leave it empty for the default (`claude-haiku-5-5`). Without a key, everything except asking a question works. Never commit `.env` or paste a key into code or chat.

### Ask with our fine-tuned model (optional)

The question box has a **Query model** selector: the API model (default) or our own fine-tuned model (Story 10). Our model writes only the search query; the API model still words the answer. It runs on your machine, outside Docker, so it can use the Mac's GPU:

```bash
pip install -r training/requirements-serve.txt   # torch, transformers, peft
python training/serve_query_model.py --host 0.0.0.0   # reads HF_TOKEN from .env the first time
```

The first start downloads about 3 GB. When it prints `Serving ... on http://0.0.0.0:8001/v1`, choose **Our fine-tuned model** in the question box. If it isn't running, asking with it says the language model is unavailable and offers to switch back.

### Running without Docker

The services still run directly if you prefer:

```bash
# backend
cd backend && python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload       # needs OPENSEARCH_URL set

# frontend
cd frontend && npm ci && npm run dev
```

## Contributing

1. Pick a task from the Scrum board and put your name on it.
2. Create a branch from `main`, for example `feature/12-ci-setup`.
3. Open a pull request, fill in the template, and get one teammate's review.
4. Merge only when CI passes and the Definition of Done is checked.

**Read [`AGENTS.md`](AGENTS.md) before you start.** It has the folder layout, data schemas, API contract and team rules. AI coding agents read it automatically. Current assignments, dependencies and contract decisions: [`docs/sprint-4-kickoff.md`](docs/sprint-4-kickoff.md). Earlier starter prompts remain in the Sprint 1–3 kickoff guides.

Sprint 4 has [shared and personal agent prompts](docs/sprint-4-kickoff.md#starter-prompts)
and [Scrum notes and burnup tracking](docs/sprint-4-scrum.md).
