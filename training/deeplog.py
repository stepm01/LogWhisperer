"""DeepLog-style next-event model (Du et al., CCS 2017) for HDFS blocks.

An LSTM reads the last ``window`` events of a block and predicts the next one.
It is trained on normal blocks only. At test time a block is flagged when any
of its actual events is outside the model's top ``k`` guesses; ``k`` is tuned
on validation.

Two additions to the paper:
- every block ends with an END token, so a block that stops early (about a
  third of HDFS anomalies are just short) is a surprise too;
- windows are left-padded, so a block's first events are checked as well.

HDFS blocks repeat the same few patterns, so (window, next event) pairs are
deduplicated: training and scoring run once per distinct pair, not once per
occurrence.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
from torch import nn

PAD = 0


@dataclass(frozen=True)
class Pairs:
    """Distinct (window, next event) pairs and how often each one occurs."""

    windows: np.ndarray  # (n, window) int64
    targets: np.ndarray  # (n,) int64
    counts: np.ndarray  # (n,) int64


def end_token(num_events: int) -> int:
    """Events are 1..num_events, so END comes right after them."""
    return num_events + 1


def vocab_size(num_events: int) -> int:
    return num_events + 2  # PAD, the events, END


def block_windows(sequence: np.ndarray, window: int, end: int) -> tuple[np.ndarray, np.ndarray]:
    """Every (previous ``window`` events, next event) pair of one block, END included."""
    extended = np.concatenate([np.zeros(window, dtype=np.int64), sequence.astype(np.int64), [end]])
    steps = len(sequence) + 1
    index = np.arange(window)[None, :] + np.arange(steps)[:, None]
    return extended[index], extended[window : window + steps]


def collect_pairs(
    sequences: list[np.ndarray], window: int, end: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """All pairs of many blocks, plus which block each pair came from."""
    windows, targets, owners = [], [], []
    for owner, sequence in enumerate(sequences):
        w, t = block_windows(sequence, window, end)
        windows.append(w)
        targets.append(t)
        owners.append(np.full(len(t), owner, dtype=np.int64))
    if not windows:
        empty = np.zeros((0, window), dtype=np.int64)
        return empty, np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
    return np.concatenate(windows), np.concatenate(targets), np.concatenate(owners)


def distinct_pairs(windows: np.ndarray, targets: np.ndarray) -> tuple[Pairs, np.ndarray]:
    """Deduplicate pairs. Also returns, for every input pair, the index of its distinct pair."""
    stacked = np.concatenate([windows, targets[:, None]], axis=1)
    unique, inverse, counts = np.unique(stacked, axis=0, return_inverse=True, return_counts=True)
    pairs = Pairs(unique[:, :-1], unique[:, -1], counts)
    return pairs, inverse.reshape(-1)


class NextEventLSTM(nn.Module):
    """Embedding -> LSTM -> logits over the vocabulary."""

    def __init__(self, vocab: int, embedding: int = 16, hidden: int = 64, layers: int = 2) -> None:
        super().__init__()
        self.embed = nn.Embedding(vocab, embedding, padding_idx=PAD)
        self.lstm = nn.LSTM(embedding, hidden, num_layers=layers, batch_first=True)
        self.out = nn.Linear(hidden, vocab)

    def forward(self, windows: torch.Tensor) -> torch.Tensor:
        hidden, _ = self.lstm(self.embed(windows))
        return self.out(hidden[:, -1])


def pair_weights(counts: np.ndarray, weighting: str) -> np.ndarray:
    """How much each distinct pair counts in the loss.

    ``count`` matches the raw data; ``log`` and ``uniform`` give rare but normal
    patterns more say, so they're less likely to end up outside the top k.
    """
    if weighting == "count":
        return counts.astype(np.float64)
    if weighting == "log":
        return np.log1p(counts).astype(np.float64)
    if weighting == "uniform":
        return np.ones(len(counts))
    raise ValueError(f"Unknown weighting {weighting!r}; use count, log or uniform.")


def train_model(
    model: NextEventLSTM,
    pairs: Pairs,
    *,
    weighting: str,
    epochs: int,
    batch_size: int,
    learning_rate: float,
    device: torch.device,
    seed: int,
    on_epoch=None,
) -> list[float]:
    """Train on distinct pairs with a weighted cross-entropy. Returns the loss per epoch."""
    generator = torch.Generator().manual_seed(seed)
    windows = torch.from_numpy(pairs.windows).to(device)
    targets = torch.from_numpy(pairs.targets).to(device)
    weights = torch.from_numpy(pair_weights(pairs.counts, weighting)).float().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    loss_fn = nn.CrossEntropyLoss(reduction="none")
    losses = []
    model.to(device).train()
    for epoch in range(epochs):
        order = torch.randperm(len(targets), generator=generator).to(device)
        total, weight_sum = 0.0, 0.0
        for start in range(0, len(order), batch_size):
            batch = order[start : start + batch_size]
            loss = (loss_fn(model(windows[batch]), targets[batch]) * weights[batch]).sum()
            optimizer.zero_grad()
            (loss / weights[batch].sum()).backward()
            optimizer.step()
            total += loss.item()
            weight_sum += weights[batch].sum().item()
        losses.append(total / weight_sum)
        if on_epoch:
            on_epoch(epoch, losses[-1])
    return losses


@torch.no_grad()
def target_ranks(
    model: NextEventLSTM, pairs: Pairs, device: torch.device, batch_size: int = 8192
) -> tuple[np.ndarray, np.ndarray]:
    """For each pair: how many events the model rated above the actual one (0 = top guess),
    and the probability it gave the actual one."""
    model.to(device).eval()
    ranks, probs = [], []
    for start in range(0, len(pairs.targets), batch_size):
        windows = torch.from_numpy(pairs.windows[start : start + batch_size]).to(device)
        targets = torch.from_numpy(pairs.targets[start : start + batch_size]).to(device)
        probabilities = torch.softmax(model(windows), dim=1)
        actual = probabilities.gather(1, targets[:, None])
        ranks.append((probabilities > actual).sum(dim=1).cpu().numpy())
        probs.append(actual[:, 0].cpu().numpy())
    if not ranks:
        return np.zeros(0, dtype=np.int64), np.zeros(0)
    return np.concatenate(ranks), np.concatenate(probs)


def block_scores(
    pair_ranks: np.ndarray, pair_probs: np.ndarray, inverse: np.ndarray, owners: np.ndarray, blocks: int
) -> tuple[np.ndarray, np.ndarray]:
    """Per block: the worst rank among its events, and the lowest probability."""
    worst_rank = np.zeros(blocks, dtype=np.int64)
    lowest_prob = np.ones(blocks)
    np.maximum.at(worst_rank, owners, pair_ranks[inverse])
    np.minimum.at(lowest_prob, owners, pair_probs[inverse])
    return worst_rank, lowest_prob


def f1_scores(labels: np.ndarray, flagged: np.ndarray) -> dict[str, float]:
    """Precision, recall and F1 for the anomaly class."""
    true_pos = int(np.sum(flagged & (labels == 1)))
    precision = true_pos / max(int(flagged.sum()), 1)
    recall = true_pos / max(int((labels == 1).sum()), 1)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def best_k(labels: np.ndarray, worst_rank: np.ndarray, vocab: int) -> tuple[int, list[dict]]:
    """The k with the best F1 on these (validation) labels. Ties go to the smaller k."""
    sweep = [{"k": k, **f1_scores(labels, worst_rank >= k)} for k in range(1, vocab)]
    best = max(sweep, key=lambda row: (row["f1"], -row["k"]))
    return best["k"], sweep
