"""Tests for the BGL detector training (US-8-T-3); made-up lines, no dataset or keys."""

import json
import sys
from pathlib import Path

import pytest

TRAINING = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRAINING))
sys.path.insert(0, str(TRAINING.parent / "backend"))

import bgl  # noqa: E402
import export_bgl_lookup_model as export  # noqa: E402
from app.anomaly.model import AnomalyModelUnavailableError, BlockScore, LookupRuleModel  # noqa: E402
from app.anomaly.scoring import score_blocks  # noqa: E402
from app.parsing import BglEventMatcher, EventMatcher, parse_bgl_line  # noqa: E402

PARITY = "instruction cache parity error corrected"  # B77
TLB = "data TLB error interrupt"  # B55
CORE = "generating core.2275"  # B67
UNKNOWN = "something no template matches at all"


def line(node, message, label="-", time="2005-06-03-15.42.50.363779"):
    return f"{label} 1117838570 2005.06.03 {node} {time} {node} RAS KERNEL INFO {message}"


A, B, C = "R02-M1-N0-C:J12-U11", "R03-M0-N1-C:J02-U01", "R04-M1-NF-C:J17-U01"
PIECE = [
    line(A, PARITY),
    line(B, TLB, label="KERNDTLB"),
    line(A, PARITY),
    line(C, UNKNOWN),
    "- 1117838570 2005.06.03 - 2005-06-03-15.42.50.363779 - RAS KERNEL INFO Kill job 1 timed out.",
    line(A, CORE),
]


class Recording:
    """An AnomalyModel that records the sequences score_blocks passes it."""

    name = "recording"

    def __init__(self):
        self.sequences = None

    def score(self, sequences):
        self.sequences = [list(s) for s in sequences]
        return [BlockScore(score=0.0, flagged=False) for _ in sequences]


def unit(unit_id, events, anomalous=False, piece=0):
    return bgl.Unit(unit_id, piece, tuple(events), anomalous, len(events))


# 1 ---------------------------------------------------------------------------


def test_US_8_T_3_units_match_what_score_blocks_passes_to_the_model():
    units = bgl.piece_units(7, PIECE)
    recording = Recording()
    score_blocks([parse_bgl_line(text, n) for n, text in enumerate(PIECE, 1)], recording)
    assert [list(u.events) for u in units] == recording.sequences
    assert [u.unit_id for u in units] == [
        f"p007:bgl_node_{A}",
        f"p007:bgl_node_{B}",
        f"p007:bgl_node_{C}",
    ]
    assert units[0].events == ("B77", "B77", "B67")
    assert units[2].events == () and units[2].lines == 1  # counted, but no event


def test_US_8_T_3_an_unparsed_line_forms_no_unit():
    units = bgl.piece_units(0, [PIECE[4]])
    assert units == []


# 2 ---------------------------------------------------------------------------


def test_US_8_T_3_a_unit_is_anomalous_when_any_line_has_an_alert_label():
    rows = [line(A, PARITY), line(A, PARITY, label="KERNMC"), line(B, TLB), line(B, TLB)]
    units = {u.unit_id: u for u in bgl.piece_units(0, rows)}
    assert units[f"p000:bgl_node_{A}"].anomalous is True
    assert units[f"p000:bgl_node_{B}"].anomalous is False
    assert bgl.label_of(rows[1]) == "KERNMC"


def test_US_8_T_3_the_label_never_reaches_the_parsed_fields():
    alert = parse_bgl_line(line(A, PARITY, label="KERNMC"), 1)
    normal = parse_bgl_line(line(A, PARITY), 1)
    assert alert.model_dump(exclude={"raw"}) == normal.model_dump(exclude={"raw"})


# 3 ---------------------------------------------------------------------------


def test_US_8_T_3_pieces_are_consecutive_slices_and_the_same_node_differs_per_piece():
    rows = [line(A, PARITY)] * 5
    assert [(p, len(chunk)) for p, chunk in bgl.pieces(rows, size=2)] == [(0, 2), (1, 2), (2, 1)]
    ids = [u.unit_id for u in bgl.build_units(rows, size=2)]
    assert ids == [f"p000:bgl_node_{A}", f"p001:bgl_node_{A}", f"p002:bgl_node_{A}"]


def test_US_8_T_3_bgl_v1_assigns_pieces_chronologically_60_20_20():
    parts = [bgl.part_of(piece, 48) for piece in range(48)]
    assert parts[:29] == ["train"] * 29
    assert parts[29:39] == ["validation"] * 10
    assert parts[39:] == ["test"] * 9


def test_US_8_T_3_the_demo_slice_is_entirely_in_test():
    first, last = 4_180_001, 4_280_000  # bgl_demo.log in BGL.log (scripts/README.md)
    pieces = {(n - 1) // bgl.PIECE_LINES for n in (first, last)}
    assert {bgl.part_of(p, 48) for p in range(min(pieces), max(pieces) + 1)} == {"test"}


def test_US_8_T_3_the_saved_split_file_describes_the_same_rule():
    saved = json.loads(bgl.SPLIT_FILE.read_text())
    assert saved["piece_lines"] == bgl.PIECE_LINES and saved["total_pieces"] == 48
    assert saved["parts"]["train"]["pieces"] == [0, 28]
    assert saved["parts"]["validation"]["pieces"] == [29, 38]
    assert saved["parts"]["test"]["pieces"] == [39, 47]
    assert saved["parts"]["test"]["lines"][1] == saved["total_lines"] == 4_747_963


# 4 ---------------------------------------------------------------------------


def split_file(tmp_path, units, total_pieces=5):
    summary = bgl.summarize_split(bgl.split_units(units, total_pieces), total_pieces, 450)
    path = tmp_path / "bgl_v1.json"
    path.write_text(json.dumps(summary))
    return path


UNITS = [unit(f"p{p:03d}:bgl_node_X{p}", ["B77"], piece=p) for p in range(5)]


def test_US_8_T_3_loading_bgl_v1_checks_counts_and_checksums(tmp_path):
    path = split_file(tmp_path, UNITS)
    parts = bgl.load_bgl_v1_parts(UNITS, path)
    assert [len(parts[p]) for p in bgl.PARTS] == [3, 1, 1]
    renamed = [*UNITS[:-1], unit("p004:bgl_node_OTHER", ["B77"], piece=4)]
    with pytest.raises(ValueError, match="test part doesn't match"):
        bgl.load_bgl_v1_parts(renamed, path)
    with pytest.raises(ValueError, match="train part doesn't match"):
        bgl.load_bgl_v1_parts(UNITS[1:], path)


# 5 ---------------------------------------------------------------------------


def test_US_8_T_3_normal_vectors_come_only_from_normal_training_units():
    train = [
        unit("p000:a", ["B77", "B77"]),
        unit("p000:b", ["B55"], anomalous=True),
        unit("p001:c", ["B67"]),
    ]
    model = export.build_lookup_model(train, bgl.EVENT_IDS)
    vectors = {tuple(v) for v in model["normal_vectors"]}
    assert vectors == {
        export.count_vector(["B77", "B77"], bgl.EVENT_IDS),
        export.count_vector(["B67"], bgl.EVENT_IDS),
    }
    assert model["trained_on"]["normal_units"] == 2
    assert model["trained_on"]["split"] == "bgl_v1"


# 6 ---------------------------------------------------------------------------


def test_US_8_T_3_scores_use_the_backend_rule_and_empty_units_are_never_flagged():
    model = export.build_lookup_model([unit("p000:a", ["B77"])], bgl.EVENT_IDS)
    units = [
        unit("p040:seen", ["B77"]),  # seen normal vector: not flagged
        unit("p040:new", ["B77", "B77"], anomalous=True),  # unseen: true positive
        unit("p040:false", ["B55"]),  # unseen but normal: false positive
        unit("p040:empty", [], anomalous=True),  # no events: never flagged (false negative)
    ]
    assert export.flags(model, units) == [False, True, True, False]
    assert export.evaluate(model, units) == {
        "precision": 0.5,
        "recall": 0.5,
        "f1": 0.5,
        "tp": 1,
        "fp": 1,
        "fn": 1,
        "units": 4,
        "anomalous": 2,
    }
    assert export.scores([False], [False]) == {
        "precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 0, "units": 1, "anomalous": 0,
    }


# 7 ---------------------------------------------------------------------------


@pytest.fixture
def model_file(tmp_path):
    train = [unit("p000:a", ["B77"]), unit("p000:b", ["B55", "B67"])]
    model = export.build_lookup_model(train, bgl.EVENT_IDS)
    path = tmp_path / "bgl_lookup.json"
    path.write_text(json.dumps(model))
    return model, path


def test_US_8_T_3_the_export_loads_in_the_backend_with_bgl_event_ids(model_file):
    model, path = model_file
    assert (model["type"], model["name"]) == ("lookup-rule", "lookup-rule-bgl-v1")
    assert model["event_ids"] == list(BglEventMatcher().event_ids)
    loaded = LookupRuleModel.load(path, BglEventMatcher().event_ids)
    assert loaded.name == "lookup-rule-bgl-v1"
    units = [unit("p040:x", ["B77"]), unit("p040:y", ["B77", "B77"]), unit("p040:z", [])]
    backend = [score.flagged for score in loaded.score([u.events for u in units])]
    assert backend == export.flags(model, units) == [False, True, False]


def test_US_8_T_3_the_default_load_still_expects_hdfs_ids(model_file, tmp_path):
    _, path = model_file
    with pytest.raises(AnomalyModelUnavailableError, match="different event IDs"):
        LookupRuleModel.load(path)
    hdfs = tmp_path / "hdfs.json"
    ids = list(EventMatcher().event_ids)
    hdfs.write_text(
        json.dumps({"type": "lookup-rule", "name": "lookup-rule-hdfs-v1", "event_ids": ids,
                    "normal_vectors": [[0] * len(ids)]})
    )
    assert LookupRuleModel.load(hdfs).name == "lookup-rule-hdfs-v1"


# 8 ---------------------------------------------------------------------------


class FakeApi:
    def __init__(self):
        self.calls = []

    def upload_folder(self, *, repo_id, folder_path, path_in_repo, commit_message):
        files = sorted(p.name for p in Path(folder_path).iterdir())
        self.calls.append((repo_id, path_in_repo, files))


def test_US_8_T_3_the_model_and_metrics_upload_under_the_model_name(model_file, tmp_path, monkeypatch):
    monkeypatch.delenv("HF_REPO", raising=False)
    _, path = model_file
    metrics = tmp_path / "m.json"
    metrics.write_text("{}")
    api = FakeApi()
    url = export.upload({"bgl_lookup.json": path, "metrics.json": metrics}, api=api)
    assert api.calls == [
        ("logwhisperer-models/logwhisperer", "lookup-rule-bgl-v1", ["bgl_lookup.json", "metrics.json"])
    ]
    assert url.endswith("/tree/main/lookup-rule-bgl-v1")


def test_US_8_T_3_without_hf_token_nothing_is_uploaded(model_file, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    _, path = model_file
    assert export.upload({"bgl_lookup.json": path}) is None
