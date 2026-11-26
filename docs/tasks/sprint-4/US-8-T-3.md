---
id: US-8-T-3
story: US-8
sprint: 4
assignee: Stepan Muradkhanyan
estimate_hours: 4
---

# Train and evaluate the lookup-rule detector on a chronological BGL test split

## Description
Serves US-8 (detect anomalies in a second log format; GitHub #8, task #144).
Story 8's second acceptance criterion is that the detector is evaluated on a
BGL test split and its F1 is recorded. This slice does that, and exports a BGL
model file for the backend so #145 can score BGL uploads.

Spike 5 (#140) chose the unit the app scores: every parsed line of one upload
with the same node, named `bgl_node_<node>`. Training uses the same unit. Loghub's
`BGL.log` (4,747,963 lines) is cut into upload-sized pieces of 100,000
consecutive lines, and each node within a piece is one unit. A unit is
anomalous when any of its lines has a label other than `-`.

Out of scope:
- scoring BGL uploads and choosing the model by file format (#145);
- DeepLog on BGL (a stretch in #144);
- changing the HDFS model or its results.

## Specs
- **`training/bgl.py`:**
  - Reads `data/raw/BGL/BGL.log`.
  - Each line goes through the app's own BGL parser (`parse_bgl_line`), with
    line numbers counted from 1 within its piece. The parser ignores the
    leading label and assigns B1–B120 event IDs (#142).
  - The label (the first token) is used only as ground truth.
- **Units:**
  - **ID:** `p<piece, 3 digits>:<block_id>`, for example
    `p041:bgl_node_R02-M1-N0-C:J12-U11`.
  - **Events:** the unit's lines' `event_id` values in line order, skipping
    lines without one. This is exactly the sequence `score_blocks` passes to
    the model for that node.
  - **What doesn't form a unit:** an unparsed line (such as a `-` node) belongs
    to no unit.
  - **Cache:** units are cached in `data/processed/bgl_units.json.gz`, which is
    git-ignored.
- **Split `bgl_v1`** (`training/splits/bgl_v1.json`, documented in
  `training/splits/README.md`):
  - **Pieces:** pieces `0…47`; piece 47 holds the last 47,963 lines.
  - **Parts by piece index:** train is pieces 0–28 (the earliest 60%),
    validation is pieces 29–38 (the next 20%), and test is pieces 39–47 (the
    latest 20%).
  - **Demo slice:** `bgl_demo.log` (lines 4,180,001–4,280,000) falls entirely
    in test.
  - **What the file records:** for each part, its line range, unit and
    anomalous-unit counts, and a SHA-256 of the sorted unit IDs.
  - **Loading:** the loader recomputes the parts and stops if a count or
    checksum differs.
- **`training/export_bgl_lookup_model.py`:**
  - **Model:** builds the lookup rule from the normal training units' event
    count vectors, with one column per BGL event ID in `BglEventMatcher` order.
  - **Flagging:** a unit is flagged when it has at least one event and its
    vector is not among them. This is the backend's `LookupRuleModel` rule.
  - **Metrics:** prints precision, recall, F1 and counts for validation, and
    for test only with `--test` (the test part is used once, for the final
    numbers).
  - **Model file:** writes `models/bgl_lookup.json` with `type: lookup-rule`,
    `name: lookup-rule-bgl-v1`, the BGL `event_ids`, `normal_vectors` and
    `trained_on`.
  - **Logging and upload:** logs to Weights & Biases (offline without
    `WANDB_API_KEY`), then uploads the model file and `metrics.json` to
    `lookup-rule-bgl-v1/` in the team's Hugging Face repository. Without
    `HF_TOKEN`, nothing is uploaded.
- **Backend:** `LookupRuleModel.load(path, expected_event_ids=None)`. Without
  the argument it expects the HDFS IDs as today; #145 passes
  `BglEventMatcher().event_ids` for BGL files.
- **`docs/results.md`:** the BGL validation and test rows, with the split and
  the commit, next to the HDFS rows.

## Requirements
- Reuse the app's parser, BGL event matcher and unit IDs; don't change them.
- **HDFS stays the same:**
  - HDFS loading, scoring and the default `MODEL_PATH` behavior don't change;
  - no AGENTS.md contract changes.
- **Never in Git:** datasets, caches and model files. The model goes to Hugging
  Face.
- **Tests:**
  - use made-up BGL lines, with no dataset, OpenSearch or keys;
  - every test name starts with `test_US_8_T_3_`;
  - run `pytest training/tests`, the backend tests, and
    `ruff check --config backend/pyproject.toml training`.

## Acceptance criteria
1. Units are built per piece and node from the app's parser. Each unit's
   events equal the sequence `score_blocks` passes to the model, and an
   unparsed line forms no unit.
2. A unit is labeled anomalous exactly when at least one of its lines has a
   label other than `-`.
3. Pieces are consecutive 100,000-line slices, and `bgl_v1` assigns pieces 0–28
   to train, 29–38 to validation and 39–47 to test. Every line of the demo
   slice is in test.
4. Loading `bgl_v1` stops with an error when a part's unit count or checksum
   differs from `bgl_v1.json`.
5. The model's normal vectors come only from normal training units, never
   from validation, test or anomalous units.
6. Precision, recall and F1 use the backend's flagging rule, and a unit with no
   events is never flagged.
7. The exported file has type `lookup-rule`, name `lookup-rule-bgl-v1` and the
   BGL event IDs. `LookupRuleModel.load` with the BGL event IDs loads it and
   flags the same units. The default (HDFS) load rejects it, and HDFS model
   files still load as before.
8. With a Hugging Face token the model file and metrics are uploaded to
   `lookup-rule-bgl-v1/`; without one nothing is uploaded.
