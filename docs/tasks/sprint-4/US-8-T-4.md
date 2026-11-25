---
id: US-8-T-4
story: US-8
sprint: 4
assignee: Gantamir
estimate_hours: 3
---

# Score an uploaded BGL file's nodes for anomalies with a BGL model

## Description
Serves US-8 (detect anomalies in a second log format; GitHub #8, task #145). Uploads already detect BGL (`format: "bgl"`) and parse it into one scored unit per node (`bgl_node_<node>`), but the upload still scores everything with the HDFS model, whose event IDs don't exist in BGL. This slice makes the upload pick its model by the detected format, so a BGL file stores scored units in the `anomalies` index and `GET /api/anomalies` returns the flagged ones.

Out of scope: training and exporting the BGL model file (US-8-T-3, #144), assigning BGL event IDs (US-8-T-2, #142), serving any model type other than the lookup rule (an LSTM or our fine-tuned model), the frontend (US-8-T-5 and #146), and changing how HDFS is scored.

## Specs
- **`get_anomaly_model(log_format: str = "hdfs") -> AnomalyModel`** (`backend/app/anomaly/model.py`):
  - for `"bgl"` it loads the lookup-rule file at `BGL_MODEL_PATH` (default `models/bgl_lookup.json`; a relative path is read from the repo root, like `MODEL_PATH`);
  - for any other value it behaves exactly as today and loads `MODEL_PATH`.
  - Loading happens on first use, never at import or startup. A successful load is cached per path, and a failed load is not cached, so adding the file fixes the next upload without a restart.
- **`LookupRuleModel.load(path, expected_event_ids=None)`** checks the file's `event_ids` against `expected_event_ids`, which defaults to the HDFS `EventMatcher().event_ids`. For BGL the expected IDs are `BglEventMatcher().event_ids` (from `app.parsing`). A file whose type, vectors or event IDs don't fit raises `AnomalyModelUnavailableError`. So an HDFS model file given as `BGL_MODEL_PATH`, or a BGL file given as `MODEL_PATH`, is rejected.
- **`get_block_scorer`** (`backend/app/api/upload.py`): the scorer it returns now takes the detected format first: `scorer(log_format, lines) -> list[BlockResult]`, and uses `get_anomaly_model(log_format)`. `score_blocks` is unchanged, since it already groups by `block_ids`, which hold `bgl_node_<node>` for BGL lines.
- **`POST /api/logs/upload`** with a BGL file:
  - `201` with `format: "bgl"`, `blocks_total` = the number of distinct nodes (units) and `blocks_flagged` = how many the model flagged;
  - each unit is stored through `index_anomalies` with `block_id` `bgl_node_<node>` and `model` set to the BGL model file's `name`.
- **Failure:** if the BGL model file is missing, unreadable or doesn't match the BGL event IDs, the upload returns `500 {"detail": "The anomaly model is not available."}` before anything is indexed, so neither the lines nor the anomalies are written.
- **Isolation:** an HDFS upload never loads the BGL model, and a BGL upload never loads the HDFS one. An HDFS upload's response and stored results are unchanged.
- **Configuration:** `BGL_MODEL_PATH` appears in the AGENTS.md environment variable list, in `.env.example`, and in `docker-compose.yml` as `BGL_MODEL_PATH: /models/bgl_lookup.json`.

## Requirements
- **Depends on #175** (`BglEventMatcher` and the BGL event IDs). Start the implementation from a `main` that includes it. The real BGL model file comes from #144; the tests make their own small model files and don't need it.
- Reuse `LookupRuleModel`, `score_blocks`, `index_anomalies` and `AnomalyModelUnavailableError`. Do not change the `anomalies` index, the upload response fields or `GET /api/anomalies`.
- Existing upload tests are updated only for the scorer's new `log_format` parameter. Their assertions stay, and every existing HDFS test keeps passing.
- Update `AGENTS.md` in the same pull request: the `BGL_MODEL_PATH` variable, the `get_anomaly_model` signature, and the upload `500` description.
- No new dependencies. Tests use fakes and temporary model files: no OpenSearch, API key or real model in CI.

## Acceptance criteria
1. With `BGL_MODEL_PATH` set to a valid BGL lookup-rule file, `get_anomaly_model("bgl")` returns a model with the file's `name`.
2. Without `BGL_MODEL_PATH`, `get_anomaly_model("bgl")` reads `models/bgl_lookup.json` from the repo root, whatever the working directory.
3. `get_anomaly_model("bgl")` raises `AnomalyModelUnavailableError` for a model file whose event IDs are not the BGL ones.
4. `get_anomaly_model("hdfs")` raises `AnomalyModelUnavailableError` for a `MODEL_PATH` file whose event IDs are the BGL ones.
5. A missing BGL model file raises `AnomalyModelUnavailableError`, and adding the file afterwards makes the next call succeed.
6. `get_anomaly_model()` with no argument still loads the HDFS model from `MODEL_PATH` as before.
7. Uploading a BGL file with the real parser and a temporary BGL model file returns `201` with `format: "bgl"`, and `blocks_total` and `blocks_flagged` count units: a node whose event counts the model has not seen is flagged and a node it has seen is not.
8. A BGL upload passes `index_anomalies` one result per node, with `block_id` `bgl_node_<node>` and `model` equal to the BGL model's name.
9. When the BGL model is unavailable, the upload returns `500` with "The anomaly model is not available." and neither indexer is called.
10. An HDFS upload's response and stored results are unchanged, and a missing BGL model does not affect it.
