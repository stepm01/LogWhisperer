"""Tests for the BGL lookup rule v2 (US-8-T-6); made-up units, no dataset or keys."""

import inspect
import json
import sys
from pathlib import Path

import pytest

TRAINING = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRAINING))
sys.path.insert(0, str(TRAINING.parent / "backend"))

import bgl  # noqa: E402
import export_bgl_lookup_model as export  # noqa: E402
from app.anomaly.model import AnomalyModelUnavailableError, LookupRuleModel  # noqa: E402
from app.parsing import BglEventMatcher, EventMatcher  # noqa: E402

IDS = bgl.EVENT_IDS


def unit(name, events, anomalous=False):
    return bgl.Unit(f"p000:{name}", 0, tuple(events), anomalous, len(events))


TRAIN = [
    unit("a", ["B77", "B77"]),  # normal
    unit("b", ["B55"]),  # normal
    unit("c", ["B67", "B55"], anomalous=True),  # anomalous: B67 is seen in training, not in normal units
]


# 1 ---------------------------------------------------------------------------


def test_US_8_T_6_events_never_seen_in_training_are_not_counted():
    model = export.build_lookup_model(TRAIN, IDS, "v2", cap=3)
    assert model["counted_events"] == [e for e in IDS if e in {"B77", "B55", "B67"}]
    new_normal_message = unit("x", ["B77", "B77", "B70", "B70"])  # B70 never seen in training
    assert export.flags(model, [new_normal_message]) == [False]
    only_unseen = unit("y", ["B70"])
    assert export.flags(model, [only_unseen]) == [False]  # nothing counted: not judged
    v1 = export.build_lookup_model(TRAIN, IDS, "v1")
    assert export.flags(v1, [new_normal_message]) == [True]  # the v1 false alarm


# 2 ---------------------------------------------------------------------------


def test_US_8_T_6_counts_above_the_cap_give_the_same_vector():
    many = export.count_vector(["B77"] * 40, IDS, cap=3)
    few = export.count_vector(["B77"] * 3, IDS, cap=3)
    assert many == few
    assert export.count_vector(["B77"] * 2, IDS, cap=3) != few
    model = export.build_lookup_model(TRAIN + [unit("d", ["B77"] * 3)], IDS, "v2", cap=3)
    assert export.flags(model, [unit("z", ["B77"] * 40)]) == [False]


# 3 ---------------------------------------------------------------------------


def test_US_8_T_6_normal_vectors_come_only_from_normal_training_units():
    model = export.build_lookup_model(TRAIN, IDS, "v2", cap=1)
    vectors = {tuple(v) for v in model["normal_vectors"]}
    counted = model["counted_events"]
    assert vectors == {
        export.count_vector(["B77", "B77"], IDS, counted, 1),
        export.count_vector(["B55"], IDS, counted, 1),
    }
    assert export.count_vector(["B67", "B55"], IDS, counted, 1) not in vectors
    assert model["trained_on"]["normal_units"] == 2


# 4 ---------------------------------------------------------------------------


def test_US_8_T_6_tune_reports_every_cap_and_picks_the_best_validation_f1():
    train = [unit("n1", ["B77"]), unit("n2", ["B77", "B77"])]
    validation = [
        unit("v1", ["B77"] * 5),  # normal: flagged unless capped at 2 or less
        unit("v2", ["B77", "B55", "B55"], anomalous=True),  # B55 isn't counted (unseen)
        unit("v3", ["B77", "B77", "B77"], anomalous=True),
    ]
    cap, table = export.tune(train, validation, IDS, caps=(1, 2, 3, None))
    assert [row["cap"] for row in table] == [1, 2, 3, None]
    assert all({"precision", "recall", "f1"} <= row.keys() for row in table)
    best = max(row["f1"] for row in table)
    assert cap == min(row["cap"] for row in table if row["f1"] == best and row["cap"] is not None)
    assert cap == 3


def test_US_8_T_6_tune_breaks_ties_toward_the_smaller_cap_and_never_reads_test():
    train = [unit("n", ["B77"])]
    validation = [unit("v", ["B55"], anomalous=True)]  # unseen event: never flagged, every cap ties
    cap, table = export.tune(train, validation, IDS, caps=(None, 5, 2))
    assert cap == 2
    assert len({row["f1"] for row in table}) == 1
    # tune only ever receives train and validation units: there is no way to pass it test.
    assert list(inspect.signature(export.tune).parameters) == [
        "train_units", "validation_units", "event_ids", "caps"
    ]


def test_US_8_T_6_main_tunes_without_scoring_test_unless_asked(monkeypatch, tmp_path):
    parts = {
        "train": [unit("n", ["B77"])],
        "validation": [unit("v", ["B77"] * 4)],
        "test": [unit("t", ["B77"])],
    }
    evaluated = []
    real_evaluate = export.evaluate
    monkeypatch.setattr(export.bgl, "load_bgl_v1_parts", lambda: parts)
    monkeypatch.setattr(
        export, "evaluate", lambda model, units: evaluated.append(units) or real_evaluate(model, units)
    )
    assert export.main(["--tune", "--no-upload", "--out", str(tmp_path / "m.json")]) == 0
    assert all(units is not parts["test"] for units in evaluated)
    metrics = json.loads((tmp_path / "bgl_lookup_metrics.json").read_text())
    assert "test" not in metrics and metrics["count_cap"] == 1 and metrics["tuning"]


# 5 ---------------------------------------------------------------------------


def write(tmp_path, model, name="model.json"):
    path = tmp_path / name
    path.write_text(json.dumps(model))
    return path


def test_US_8_T_6_the_backend_flags_exactly_what_training_flags(tmp_path):
    model = export.build_lookup_model(TRAIN + [unit("d", ["B77"] * 3)], IDS, "v2", cap=3)
    assert model["name"] == "lookup-rule-bgl-v2" and model["count_cap"] == 3
    loaded = LookupRuleModel.load(write(tmp_path, model), BglEventMatcher().event_ids)
    units = [
        unit("p", ["B77"] * 40),
        unit("q", ["B77", "B70"]),
        unit("r", ["B67"]),
        unit("s", ["B55", "B77"]),
        unit("t", []),
        unit("u", ["B70"]),
    ]
    backend = [score.flagged for score in loaded.score([u.events for u in units])]
    assert backend == export.flags(model, units)
    assert backend == [False, True, True, True, False, False]


# 6 ---------------------------------------------------------------------------


def test_US_8_T_6_a_file_without_the_settings_scores_as_before(tmp_path):
    hdfs_ids = list(EventMatcher().event_ids)
    normal = [0] * len(hdfs_ids)
    normal[0] = 2
    path = write(tmp_path, {"type": "lookup-rule", "name": "lookup-rule-hdfs-v1",
                            "event_ids": hdfs_ids, "normal_vectors": [normal]})
    loaded = LookupRuleModel.load(path)
    first = hdfs_ids[0]
    flagged = [s.flagged for s in loaded.score([[first, first], [first] * 3, []])]
    assert flagged == [False, True, False]  # no cap: 3 counts differ from 2


@pytest.mark.parametrize(
    ("field", "value"),
    [("counted_events", ["B77", "E5"]), ("count_cap", 0), ("count_cap", "3"), ("count_cap", True)],
)
def test_US_8_T_6_invalid_settings_make_the_load_fail(tmp_path, field, value):
    model = export.build_lookup_model(TRAIN, IDS, "v2", cap=3)
    model[field] = value
    with pytest.raises(AnomalyModelUnavailableError, match="Can't read model file"):
        LookupRuleModel.load(write(tmp_path, model), BglEventMatcher().event_ids)


# 7 ---------------------------------------------------------------------------


def test_US_8_T_6_rule_v1_still_builds_the_original_model():
    v1 = export.build_lookup_model(TRAIN, IDS, "v1", cap=3)
    assert v1["name"] == "lookup-rule-bgl-v1"
    assert "counted_events" not in v1 and "count_cap" not in v1
    assert {tuple(v) for v in v1["normal_vectors"]} == {
        export.count_vector(["B77", "B77"], IDS),
        export.count_vector(["B55"], IDS),
    }
    with pytest.raises(ValueError, match="unknown rule"):
        export.build_lookup_model(TRAIN, IDS, "v3")
