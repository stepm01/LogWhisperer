---
id: US-8-T-6
story: US-8
sprint: 4
assignee: Stepan Muradkhanyan
estimate_hours: 3
---

# Cut BGL false alarms with lookup rule v2: count only seen events, cap counts

## Description
Serves US-8 (detect anomalies in a second log format; GitHub #8, task #184).
US-8-T-3 (#144) trained the lookup rule on the chronological `bgl_v1` split and
scored test F1 0.107: recall 0.998 but precision 0.056. On validation, 50,102 of
57,891 false alarms contain event B70, a normal register dump that first appears
after the training period. The v1 rule flags any unit whose count vector it has
never seen, so a new kind of normal message, or a different repeat count,
flags the unit.

v2 changes what the rule compares, not how it learns:
- events that never appear in any training unit are not counted;
- each event's count is capped.

The cap is chosen on validation. The test part is then scored once.

Built on US-8-T-3 (#183), which must merge first.

Out of scope:
- scoring BGL uploads (#145);
- DeepLog on BGL;
- changing the HDFS model or its results.

## Specs
- **`training/export_bgl_lookup_model.py`:**
  - `--rule v2` (the default) builds `lookup-rule-bgl-v2`, and `--rule v1`
    rebuilds #144's model unchanged.
  - **What v2 counts:** only the events that appear in at least one training
    unit, normal or anomalous. This list is stored as `counted_events`, in
    `event_ids` order.
  - **Cap:** each count is capped at `count_cap`.
  - **Normal vectors:** the distinct capped vectors of normal training units.
  - **Flagging:** a unit is flagged when its capped vector over counted events
    is non-empty and not among the normal vectors.
- **`--tune`:**
  - Prints validation precision, recall and F1 for the caps 1, 2, 3, 4, 5, 8
    and no cap.
  - Picks the cap with the highest validation F1; a tie goes to the smaller
    cap.
  - Never reads the test part.
- **`--test`:** adds the test scores, used once for the recorded numbers, as in
  US-8-T-3.
- **Model file:** the v2 file adds `counted_events` (a list of event IDs) and
  `count_cap` (an integer of 1 or more) to the v1 fields. It is written to
  `models/bgl_lookup.json` and uploaded to `lookup-rule-bgl-v2/`.
- **Backend `LookupRuleModel`:**
  - `load` reads the two optional fields. Without them it behaves exactly as
    today.
  - `score` ignores events not in `counted_events` and caps each count at
    `count_cap`.
  - An invalid value raises `AnomalyModelUnavailableError`. Invalid means: a
    counted event not in `event_ids`, or a cap below 1.
- **`docs/results.md`:** v2's validation and test rows, the cap and why it was
  chosen, and a note that it is the second rule measured on `bgl_v1`'s test
  part.

## Requirements
- Reuse US-8-T-3's units, `bgl_v1` split and loader unchanged.
- **HDFS stays the same:** HDFS model files, scores and AGENTS.md contracts
  don't change.
- **Never in Git:** models and data.
- **Tests:**
  - use made-up units, with no dataset or keys;
  - every test name starts with `test_US_8_T_6_`;
  - run `pytest training/tests`, the backend tests, and `ruff check` for both.

## Acceptance criteria
1. Events that appear in no training unit are not counted. A unit whose only
   unusual event is such an event is not flagged.
2. Counts are capped at `count_cap`. Two units that differ only in counts
   above the cap get the same vector.
3. Normal vectors come only from normal training units, after the cap and the
   counted-event filter.
4. `--tune` reports every candidate cap on validation and picks the
   highest-F1 cap, the smaller on a tie, without reading the test part.
5. The v2 model file has `name: lookup-rule-bgl-v2`, `counted_events` and
   `count_cap`, and the backend's `LookupRuleModel` flags exactly the units the
   training code flags.
6. A model file without the two fields scores exactly as before. An invalid
   `counted_events` or `count_cap` makes the load fail with
   `AnomalyModelUnavailableError`.
7. `--rule v1` still produces #144's v1 model.
