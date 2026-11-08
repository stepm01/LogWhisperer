"""Re-run the Spike #17 baselines on the chronological hdfs_v2 split.

Same models and settings as the spike (Isolation Forest on event counts or TF-IDF,
threshold tuned on validation, plus the "unseen count vector" lookup rule); only
the split changes. It reuses the spike's functions without changing them, and
writes to its own results file, not the spike's.

Needs the dataset in data/raw/HDFS_v1/ and ``pip install -r
spikes/17-baseline-model/requirements.txt``. Run ``training/splits/hdfs_v2.py``
first so hdfs_v2.json exists to check against::

    python training/run_baselines_v2.py
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
SPIKE = REPO_ROOT / "spikes/17-baseline-model/baseline.py"
DEFAULT_RESULTS = Path(__file__).resolve().parent / "results/hdfs_v2_baselines.json"

sys.path.insert(0, str(REPO_ROOT / "training/splits"))
import hdfs_v2  # noqa: E402

# The spike folder name has a hyphen, so it can't be imported with a plain import.
_spec = importlib.util.spec_from_file_location("baseline_spike", SPIKE)
assert _spec is not None and _spec.loader is not None
baseline = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = baseline  # the spike's dataclasses look themselves up here
_spec.loader.exec_module(baseline)

SEED = baseline.SEED


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=hdfs_v2.DEFAULT_DATA_DIR)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args()

    parts = hdfs_v2.load_hdfs_v2_parts(args.data_dir)
    labels = hdfs_v2.load_labels(args.data_dir / "preprocessed/anomaly_label.csv")
    events = baseline.load_or_count_events(args.data_dir, baseline.DEFAULT_CACHE)

    matrix = pd.DataFrame(events.counts, index=events.block_ids, columns=events.event_ids)
    counts = {
        part: matrix.reindex(ids, fill_value=0).to_numpy(np.float64) for part, ids in parts.items()
    }
    part_labels = {part: np.array([labels[block] for block in ids]) for part, ids in parts.items()}
    weighted = dict(zip(parts, baseline.tfidf(counts["train"], counts["validation"], counts["test"])))

    print("split:", {part: f"{len(ids):,} blocks, {part_labels[part].mean():.1%} anomalous" for part, ids in parts.items()})

    variants = [
        ("counts", counts, False),
        ("counts, normal blocks only", counts, True),
        ("tf-idf", weighted, False),
        ("tf-idf, normal blocks only", weighted, True),
    ]
    results = [
        baseline.run_variant(name, feats, part_labels, normal_only, SEED)
        for name, feats, normal_only in variants
    ]
    best = max(results, key=lambda r: r["tuned_on_validation"]["validation"]["f1"])
    lookup = baseline.unseen_vector_check(counts, part_labels)

    print(f"\n{'variant':<28}{'rule':<22}{'val F1':>8}{'test P':>8}{'test R':>8}{'test F1':>9}")
    for result in results:
        for rule in ("default", "tuned_on_validation"):
            val, test = result[rule]["validation"], result[rule]["test"]
            print(
                f"{result['variant']:<28}{rule:<22}{val['f1']:>8.3f}"
                f"{test['precision']:>8.3f}{test['recall']:>8.3f}{test['f1']:>9.3f}"
            )
    print(f"\nchosen on validation F1: {best['variant']} (tuned threshold)")
    test = lookup["test"]
    print(
        f"lookup rule (unseen count vector): val F1 {lookup['validation']['f1']:.3f}  "
        f"test P {test['precision']:.3f}  R {test['recall']:.3f}  F1 {test['f1']:.3f}  "
        f"({lookup['distinct_normal_vectors_in_train']} distinct normal vectors in train)"
    )

    args.results.parent.mkdir(parents=True, exist_ok=True)
    args.results.write_text(
        json.dumps(
            {
                "split": json.loads(hdfs_v2.DEFAULT_SPLIT_FILE.read_text())["parts"],
                "variants": results,
                "chosen": best["variant"],
                "sanity_check": lookup,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
