# BGL grouping and event matching spike (#140)

## Recommendation

Score **one unit per BGL node within one uploaded file**. Preserve file order in
the unit's event sequence and mark the unit anomalous for training/evaluation
when any of its lines has a non-`-` label. Name it
`bgl_node_<Node>`, for example `bgl_node_R02-M1-N0-C:J12-U11`.

Store that identifier in the existing `ParsedLine.block_ids`,
`anomalies.block_id` and `block_id` filter fields. This keeps the HDFS path and
the batch `AnomalyModel.score` interface unchanged. It is a deliberate reuse of
HDFS-named fields for a generic scored-unit ID; adding parallel `unit_ids`
fields would duplicate the mapping, filters, prompts and frontend state late in
the final sprint.

Use Loghub's **120 canonical BGL event templates**, not runtime Drain output.
The official structured sample assigns all 2,000 lines to those templates.
Drain produced 105 clusters but merged ten sets of distinct Loghub events.

## Sources and method

I read the required project sources first: `docs/decisions.md` sections 3 and
5, `training/README.md`, `spikes/15-drain/FINDINGS.md` and `docs/results.md`.

External sources were:

- Loghub's [BGL data and label description](https://github.com/logpai/loghub/tree/dd61d0952749ee7963bde24220d1be5ede023033/BGL): the first field is `-` for a
  normal line and an alert category otherwise.
- Le and Zhang's [ICSE 2022 controlled study](https://arxiv.org/abs/2202.04301):
  it compares fixed BGL windows with `node_id` sessions. With chronological
  training, its one-hour fixed-window DeepLog F1 was 0.426; node sessions
  reached 0.998. The paper attributes the gain to related events from one
  execution path being kept together.
- The [DeepLog paper](https://users.cs.utah.edu/~lifeifei/papers/deeplog.pdf):
  identifier fields can untangle interleaved concurrent sequences, and a
  session is anomalous if any event in it is anomalous.
- LogPai's reference [BGL window preprocessing](https://github.com/logpai/loglizer/blob/ac67f9727acb660687a77b9c8042553aaa185cd3/loglizer/dataloader.py) and
  [any-alert labeling helper](https://github.com/logpai/loglizer/blob/ac67f9727acb660687a77b9c8042553aaa185cd3/loglizer/utils.py).

The experiment used Loghub commit `dd61d0952749ee7963bde24220d1be5ede023033`:

| Ignored input | SHA-256 |
|---|---|
| `BGL_2k.log` | `2a819ea540909db682005c9cf948387a40729b5c2e9f19d430e29ce704825496` |
| `BGL_2k.log_structured.csv` | `3fe74103c0b02a28514534e2a47257a3f770135ca61afd425bbd3b9d6a31fe26` |
| `BGL_2k.log_templates.csv` | `fe156be23d4401ffeb57f15893127cbcdd59805b53e5195f3504cb7a3bf81f0a` |

`run_experiment.py` compared these candidates:

1. non-overlapping, UTC-aligned one-hour windows;
2. one-hour sliding windows stepped every 30 minutes;
3. all lines with the same first `Node` field, in file order.

Every candidate uses the same label rule: a unit is anomalous if any joined
`bgl_demo_labels.csv` row has a label other than `-`. Labels are evaluation
ground truth only; they do not go into uploaded log text or model inputs.

For event matching, Drain3 0.9.11 received only the extracted `Content` field.
Block IDs, IP addresses and absolute paths were masked first, and numeric-token
parameterization used the same threshold 0.4, depth 4 and maximum 100 children
as spike #15.

## Measurements

The sample contains 2,000 lines: 1,857 normal and 143 alert lines. It uses 120
Loghub templates and 1,778 node values. All 2,000 structured assignments match
an entry in the canonical template catalog.

| Grouping | Units | Anomalous | Line assignments | Duplicate assignments | Median / p95 / max lines |
|---|---:|---:|---:|---:|---:|
| Fixed 1 h | 456 | 49 | 2,000 | 0 | 1 / 20 / 64 |
| Sliding 1 h, 30 m step | 910 | 97 | 3,996 | 1,996 | 1 / 19 / 64 |
| Per node | 1,778 | 84 | 2,000 | 0 | 1 / 1 / 60 |

These size distributions are **not representative of a contiguous upload**.
The parser benchmark spreads 2,000 lines from `2005-06-03` through
`2006-01-03`, the full BGL time span. That is why most windows and nodes have
one sampled line, and why a repeated node can span 14,927,081 seconds. Recheck
sequence sizes on #139's contiguous roughly 100,000-line demo slice before
training #144 or scoring #145; do not change the agreed grouping silently if
that check exposes a problem.

### Tradeoffs

- **Fixed windows** do not duplicate lines and give a bounded time span, but an
  arbitrary clock boundary can split one node's related failure sequence.
- **Sliding windows** reduce that boundary effect, but almost double storage
  and scoring here. One alert can flag multiple overlapping units, making the
  panel count and citations harder to explain.
- **Per-node units** keep related ordered events together, match the published
  BGL session practice, do not duplicate lines and have an operator-recognizable
  label. The upload itself bounds the session. The cost is that a very long
  upload can create a large or long-lived node sequence, which #139's
  contiguous sample must quantify.

### Event templates

| Matcher | Templates | Assigned lines | Quality against Loghub IDs |
|---|---:|---:|---|
| Loghub catalog | 120 | 2,000 (100%) | Ground-truth assignment in the structured sample |
| Drain3 on masked messages | 105 | 2,000 (100%) | 10 impure clusters containing 63 lines (3.15%); no Loghub event was split |

Drain merged events that Loghub keeps distinct. The largest merge was 21 lines
from E101-E105 under `program interrupt: <*> <*>`. Other merges combined E30
with E32 and E53 with E54. The lower template count is therefore lost event
distinction, not better coverage. Canonical Loghub templates also give stable
event IDs across developers and runs, which the lookup model and LSTM require.

## Proposed contract for #137

1. A BGL scored unit is every parsed line in one uploaded file whose first
   `Node` field is equal. Keep those lines in `line_no` order.
2. Its ID is `bgl_node_<Node>`. The sample's node values use uppercase letters,
   digits, `_`, `-` and `:`; `NULL` and `UNKNOWN_LOCATION` are valid node
   values. `NodeRepeat` matched `Node` on all 2,000 sample lines and is ignored.
3. The BGL parser puts exactly that ID in `ParsedLine.block_ids`. HDFS continues
   to put only `blk_-?\d+` values there. No OpenSearch mapping change is needed.
4. `block_id` validation accepts either `blk_-?\d+` or
   `bgl_node_[A-Z0-9][A-Z0-9:_-]{0,63}`. The proposed 400 detail is
   `block_id must be an HDFS block or BGL node ID.` The same validation must be
   shared by log filtering and summaries.
5. `score_blocks`, `anomalies.block_id`, anomaly document IDs and the repeated
   `block_id` query parameter keep their existing shapes. IDs remain scoped by
   `file_id`, so the same node in two uploads cannot collide.
6. For `bgl_demo_labels.csv`, join labels to parsed lines by `line_no`; a node
   unit is anomalous if any joined label is not `-`.
7. #142 should match the 120 canonical Loghub templates against the parsed
   message and expose stable Loghub event IDs. Drain remains spike evidence and
   is not a production dependency.
8. BGL-aware frontend work may label the field **Unit** and display the node
   portion, but the HTTP field remains `block_id` for this release.

This contract needs the team's agreement in #137 before #141, #142, #144,
#145 or #146 treats it as final.

## Reproduce

The data files remain ignored under `data/samples/bgl_2k/`.

```bash
python3 -m venv /tmp/logwhisperer-bgl-spike
/tmp/logwhisperer-bgl-spike/bin/pip install -r spikes/15-drain/requirements.txt
/tmp/logwhisperer-bgl-spike/bin/python spikes/140-bgl/run_experiment.py --drain
python -m pytest spikes/140-bgl
ruff check --config backend/pyproject.toml spikes/140-bgl
```
