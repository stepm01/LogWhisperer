"""Write the lookup-rule model file the backend loads for anomaly scoring (#62).

The rule flags a block whose event counts no normal block in the training part
had (the "unseen count vector" check from Spike #17). This script collects those
normal vectors from the hdfs_v1 train part and saves them as a small JSON file.
The demo sample is cut from the hdfs_v1 test part, so it stays held out.

The file is not committed (``models/`` is git-ignored); regenerate it in seconds
from the cached event counts. Needs the dataset in data/raw/HDFS_v1/ and
``pip install -r spikes/17-baseline-model/requirements.txt``::

    python training/export_lookup_model.py            # writes models/baseline_lookup.json
    export MODEL_PATH=models/baseline_lookup.json     # what the backend reads
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SPIKE = REPO_ROOT / "spikes/17-baseline-model/baseline.py"
DEFAULT_OUT = REPO_ROOT / "models/baseline_lookup.json"
SPLIT_FILE = REPO_ROOT / "training/splits/hdfs_v1.json"

MODEL_TYPE = "lookup-rule"
MODEL_NAME = "lookup-rule-hdfs-v1"


def build_lookup_model(
    block_ids: Sequence[str],
    event_ids: Sequence[str],
    counts: Iterable[Sequence[int]],
    labels: dict[str, int],
    in_train: Callable[[str], bool],
) -> dict:
    """The model file contents: every distinct count vector of a normal train block.

    ``counts`` has one row per block ID, with one column per event ID.
    ``labels`` maps block ID to 1 (anomaly) or 0 (normal).
    """
    vectors: set[tuple[int, ...]] = set()
    normal_blocks = 0
    for block_id, row in zip(block_ids, counts, strict=True):
        if labels[block_id] == 0 and in_train(block_id):
            normal_blocks += 1
            vectors.add(tuple(int(count) for count in row))
    return {
        "type": MODEL_TYPE,
        "name": MODEL_NAME,
        "event_ids": list(event_ids),
        "normal_vectors": [list(vector) for vector in sorted(vectors)],
        "trained_on": {
            "split": "hdfs_v1",
            "part": "train",
            "normal_blocks": normal_blocks,
            "distinct_vectors": len(vectors),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data/raw/HDFS_v1")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    # The spike folder name has a hyphen, so it can't be imported with a plain import.
    spec = importlib.util.spec_from_file_location("baseline_spike", SPIKE)
    assert spec is not None and spec.loader is not None
    baseline = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = baseline  # the spike's dataclasses look themselves up here
    spec.loader.exec_module(baseline)

    labels = baseline.load_labels(args.data_dir / "preprocessed/anomaly_label.csv").to_dict()
    train_ids = [b for b in labels if baseline.split_part(b, baseline.SEED) == "train"]
    expected = json.loads(SPLIT_FILE.read_text())["parts"]["train"]
    if baseline.ids_checksum(train_ids) != expected["sha256_of_sorted_ids"]:
        raise SystemExit(f"Train blocks don't match {SPLIT_FILE.name}; is this HDFS_v1?")

    events = baseline.load_or_count_events(args.data_dir, baseline.DEFAULT_CACHE)
    model = build_lookup_model(
        events.block_ids,
        events.event_ids,
        events.counts,
        labels,
        lambda block_id: baseline.split_part(block_id, baseline.SEED) == "train",
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(model) + "\n")
    info = model["trained_on"]
    print(
        f"wrote {args.out}: {info['distinct_vectors']} distinct normal vectors "
        f"from {info['normal_blocks']:,} normal train blocks"
    )


if __name__ == "__main__":
    main()
