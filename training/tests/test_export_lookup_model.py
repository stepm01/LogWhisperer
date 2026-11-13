"""Tests for the lookup-model exporter; plain lists, no dataset needed."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import export_lookup_model  # noqa: E402

EVENTS = ["E1", "E2", "E3"]
BLOCKS = ["blk_a", "blk_b", "blk_c", "blk_d", "blk_e"]
COUNTS = [[1, 1, 0], [1, 1, 0], [2, 0, 0], [0, 1, 1], [1, 0, 3]]
LABELS = {"blk_a": 0, "blk_b": 0, "blk_c": 1, "blk_d": 0, "blk_e": 0}
TRAIN = {"blk_a", "blk_b", "blk_c", "blk_e"}  # blk_d is not in the train part


def build() -> dict:
    return export_lookup_model.build_lookup_model(
        BLOCKS, EVENTS, COUNTS, LABELS, lambda block_id: block_id in TRAIN
    )


def test_only_normal_train_blocks_contribute_and_duplicates_collapse() -> None:
    model = build()

    # blk_a and blk_b share a vector; blk_c is an anomaly; blk_d is outside train.
    assert model["normal_vectors"] == [[1, 0, 3], [1, 1, 0]]
    assert model["trained_on"] == {
        "split": "hdfs_v1",
        "part": "train",
        "normal_blocks": 3,
        "distinct_vectors": 2,
    }


def test_file_has_the_fields_the_backend_loader_reads() -> None:
    model = build()

    assert model["type"] == "lookup-rule"
    assert model["name"] == "lookup-rule-hdfs-v1"
    assert model["event_ids"] == EVENTS
    assert all(len(vector) == len(EVENTS) for vector in model["normal_vectors"])


def test_output_does_not_depend_on_block_order() -> None:
    reversed_model = export_lookup_model.build_lookup_model(
        BLOCKS[::-1], EVENTS, COUNTS[::-1], LABELS, lambda block_id: block_id in TRAIN
    )

    assert reversed_model == build()
