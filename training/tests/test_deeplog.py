"""Tests for deeplog.py on tiny made-up sequences; no dataset or GPU needed."""

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import torch

import deeplog

END = deeplog.end_token(3)  # events 1..3, END = 4


def test_block_windows_pads_on_the_left_and_ends_with_end() -> None:
    windows, targets = deeplog.block_windows(np.array([1, 2, 3]), window=2, end=END)
    assert windows.tolist() == [[0, 0], [0, 1], [1, 2], [2, 3]]
    assert targets.tolist() == [1, 2, 3, END]


def test_empty_block_still_predicts_end() -> None:
    windows, targets = deeplog.block_windows(np.array([], dtype=np.int8), window=2, end=END)
    assert windows.tolist() == [[0, 0]]
    assert targets.tolist() == [END]


def test_collect_pairs_tracks_which_block_each_pair_came_from() -> None:
    _, targets, owners = deeplog.collect_pairs([np.array([1]), np.array([2, 3])], window=1, end=END)
    assert targets.tolist() == [1, END, 2, 3, END]
    assert owners.tolist() == [0, 0, 1, 1, 1]


def test_distinct_pairs_counts_repeats_and_maps_back() -> None:
    windows, targets, _ = deeplog.collect_pairs([np.array([1, 2])] * 3 + [np.array([1, 3])], window=1, end=END)
    pairs, inverse = deeplog.distinct_pairs(windows, targets)
    assert len(pairs.targets) == 5  # (0->1), (1->2), (2->END), (1->3), (3->END)
    assert pairs.counts.sum() == len(targets)
    rebuilt = np.concatenate([pairs.windows[inverse], pairs.targets[inverse][:, None]], axis=1)
    assert rebuilt.tolist() == np.concatenate([windows, targets[:, None]], axis=1).tolist()


@pytest.mark.parametrize(("weighting", "expected"), [("count", [1, 9]), ("uniform", [1, 1])])
def test_pair_weights(weighting: str, expected: list[int]) -> None:
    assert deeplog.pair_weights(np.array([1, 9]), weighting).tolist() == expected


def test_log_weighting_shrinks_big_counts() -> None:
    weights = deeplog.pair_weights(np.array([1, 1000]), "log")
    assert weights[1] / weights[0] < 10


def test_unknown_weighting_is_rejected() -> None:
    with pytest.raises(ValueError, match="weighting"):
        deeplog.pair_weights(np.array([1]), "squared")


def test_block_scores_take_the_worst_event_per_block() -> None:
    ranks = np.array([0, 5, 1])
    probs = np.array([0.9, 0.01, 0.4])
    inverse = np.array([0, 1, 0, 2])  # four pairs pointing at three distinct ones
    owners = np.array([0, 0, 1, 1])
    worst, lowest = deeplog.block_scores(ranks, probs, inverse, owners, blocks=3)
    assert worst.tolist() == [5, 1, 0]  # block 2 has no pairs: never flagged
    assert lowest.tolist() == pytest.approx([0.01, 0.4, 1.0])


def test_f1_scores() -> None:
    labels = np.array([1, 1, 0, 0])
    flagged = np.array([True, False, True, False])
    assert deeplog.f1_scores(labels, flagged) == {"precision": 0.5, "recall": 0.5, "f1": 0.5}


def test_f1_scores_with_nothing_flagged() -> None:
    assert deeplog.f1_scores(np.array([1, 0]), np.array([False, False]))["f1"] == 0.0


def test_best_k_picks_the_threshold_with_the_best_f1() -> None:
    labels = np.array([1, 1, 0, 0])
    worst_rank = np.array([3, 2, 1, 0])  # anomalies rank 2+, normals rank below 2
    k, sweep = deeplog.best_k(labels, worst_rank, vocab=5)
    assert k == 2
    assert [row["k"] for row in sweep] == [1, 2, 3, 4]
    assert next(row for row in sweep if row["k"] == 2)["f1"] == 1.0


def test_model_learns_a_fixed_pattern_and_flags_a_break_in_it() -> None:
    """Normal blocks are always 1, 2, 3. A block going 1, 3 or stopping after 1 is a surprise."""
    device = torch.device("cpu")
    torch.manual_seed(0)
    windows, targets, _ = deeplog.collect_pairs([np.array([1, 2, 3])] * 20, window=2, end=END)
    pairs, _ = deeplog.distinct_pairs(windows, targets)
    model = deeplog.NextEventLSTM(deeplog.vocab_size(3), embedding=4, hidden=8, layers=1)
    losses = deeplog.train_model(
        model, pairs, weighting="count", epochs=150, batch_size=8, learning_rate=0.05, device=device, seed=0
    )
    assert losses[-1] < losses[0] / 10

    blocks = [np.array([1, 2, 3]), np.array([1, 3]), np.array([1])]
    w, t, owners = deeplog.collect_pairs(blocks, window=2, end=END)
    test_pairs, inverse = deeplog.distinct_pairs(w, t)
    ranks, probs = deeplog.target_ranks(model, test_pairs, device)
    worst, _ = deeplog.block_scores(ranks, probs, inverse, owners, len(blocks))
    flagged = worst >= 1  # k = 1: anything but the top guess is a surprise
    assert flagged.tolist() == [False, True, True]
