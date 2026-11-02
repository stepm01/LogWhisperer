"""Train and score an anomaly model on HDFS from one config file.

    python training/train.py --config training/configs/deeplog_hdfs_v1.yaml

Steps: load per-block event sequences, split blocks with the config's split
file, train on normal training blocks, pick the flag threshold k on
validation, score test once, then save the model, log to Weights & Biases and
upload to Hugging Face. See training/README.md.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
import yaml

TRAINING_DIR = Path(__file__).resolve().parent
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

import deeplog  # noqa: E402
import hdfs  # noqa: E402

OUTPUT_ROOT = hdfs.REPO_ROOT / "data/processed/models"


def git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=hdfs.REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def pick_device(name: str) -> torch.device:
    if name != "auto":
        return torch.device(name)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def lookup_rule(counts: dict[str, np.ndarray], labels: dict[str, np.ndarray]) -> dict[str, dict[str, float]]:
    """The bar from Spike #17: flag any block whose event-count vector no normal
    training block had. Recomputed here so it uses the same split as the model."""
    seen = {row.tobytes() for row in counts["train"][labels["train"] == 0]}
    return {
        part: deeplog.f1_scores(labels[part], np.array([row.tobytes() not in seen for row in counts[part]]))
        for part in ("validation", "test")
    }


def count_vectors(sequences: list[np.ndarray], num_events: int) -> np.ndarray:
    matrix = np.zeros((len(sequences), num_events + 1), dtype=np.int32)
    for row, sequence in enumerate(sequences):
        np.add.at(matrix[row], sequence.astype(np.int64), 1)
    return matrix


def start_wandb(config: dict):
    """Log to the team's W&B project. Without a key, keep the run offline to sync later."""
    import wandb

    if not os.environ.get("WANDB_API_KEY") and not os.environ.get("WANDB_MODE"):
        os.environ["WANDB_MODE"] = "offline"
        print("No WANDB_API_KEY: logging offline. Sync later with `wandb sync wandb/offline-run-*`.")
    return wandb.init(
        entity=os.environ.get("WANDB_ENTITY") or config["logging"].get("wandb_entity"),
        project=config["logging"]["wandb_project"],
        name=config["run_name"],
        config=config,
        dir=str(hdfs.REPO_ROOT),
    )


def upload_model(folder: Path, config: dict) -> str | None:
    """Upload the run's folder to the team's private model repo, under the run name."""
    token = os.environ.get("HF_TOKEN")
    repo = os.environ.get("HF_REPO") or config["output"]["hf_repo"]
    if not token:
        print(f"No HF_TOKEN: model kept at {folder}, not uploaded.")
        return None
    from huggingface_hub import HfApi

    HfApi(token=token).upload_folder(
        repo_id=repo,
        folder_path=str(folder),
        path_in_repo=config["run_name"],
        commit_message=f"Add {config['run_name']}",
    )
    url = f"https://huggingface.co/{repo}/tree/main/{config['run_name']}"
    print(f"Uploaded to {url}")
    return url


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--no-upload", action="store_true", help="skip the Hugging Face upload")
    args = parser.parse_args()

    try:
        from dotenv import load_dotenv

        load_dotenv(hdfs.REPO_ROOT / ".env")
    except ImportError:
        pass

    config = yaml.safe_load(args.config.read_text())
    if config["model"]["type"] != "lstm":
        raise SystemExit("train.py trains model.type: lstm (DeepLog). See spikes/17-baseline-model for Isolation Forest.")
    params, train_cfg = config["model"]["params"], config["train"]
    seed = config["seed"]
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = pick_device(train_cfg.get("device", "auto"))
    started = perf_counter()

    sequences = hdfs.load_sequences()
    with hdfs.open_member("preprocessed/anomaly_label.csv") as handle:
        all_labels = hdfs.load_labels(handle)
    parts = hdfs.split_blocks(hdfs.REPO_ROOT / config["split_file"], all_labels)
    index = sequences.index()
    empty = np.zeros(0, dtype=np.int8)
    seqs = {part: [sequences.of(index[b]) if b in index else empty for b in ids] for part, ids in parts.items()}
    labels = {part: np.array([all_labels[b] for b in ids]) for part, ids in parts.items()}
    num_events = len(sequences.event_ids)
    print(
        f"blocks: { {p: len(ids) for p, ids in parts.items()} }  events: {num_events}  "
        f"device: {device}  ({perf_counter() - started:.0f}s)"
    )

    lookup = lookup_rule({p: count_vectors(s, num_events) for p, s in seqs.items()}, labels)

    window, end, vocab = params["window"], deeplog.end_token(num_events), deeplog.vocab_size(num_events)
    normal_train = [s for s, label in zip(seqs["train"], labels["train"]) if label == 0]
    windows, targets, _ = deeplog.collect_pairs(normal_train, window, end)
    train_pairs, _ = deeplog.distinct_pairs(windows, targets)
    print(f"training pairs: {len(targets):,} total, {len(train_pairs.targets):,} distinct")

    run = start_wandb(config)
    model = deeplog.NextEventLSTM(vocab, params["embedding"], params["hidden"], params["layers"])
    losses = deeplog.train_model(
        model,
        train_pairs,
        weighting=params["weighting"],
        epochs=train_cfg["epochs"],
        batch_size=train_cfg["batch_size"],
        learning_rate=train_cfg["learning_rate"],
        device=device,
        seed=seed,
        on_epoch=lambda epoch, loss: (
            print(f"epoch {epoch + 1}: loss {loss:.4f}"),
            run.log({"epoch": epoch + 1, "train_loss": loss}),
        ),
    )

    scores = {}
    for part in ("validation", "test"):
        w, t, owners = deeplog.collect_pairs(seqs[part], window, end)
        pairs, inverse = deeplog.distinct_pairs(w, t)
        ranks, probs = deeplog.target_ranks(model, pairs, device)
        scores[part] = deeplog.block_scores(ranks, probs, inverse, owners, len(seqs[part]))
    k, sweep = deeplog.best_k(labels["validation"], scores["validation"][0], vocab)
    results = {part: deeplog.f1_scores(labels[part], scores[part][0] >= k) for part in ("validation", "test")}

    print(f"\nchosen on validation: k = {k}")
    print(f"{'model':<34}{'val F1':>8}{'test P':>8}{'test R':>8}{'test F1':>9}")
    for name, row in (("DeepLog LSTM", results), ("lookup rule (Spike #17)", lookup)):
        test = row["test"]
        print(f"{name:<34}{row['validation']['f1']:>8.3f}{test['precision']:>8.3f}{test['recall']:>8.3f}{test['f1']:>9.3f}")

    folder = OUTPUT_ROOT / config["run_name"]
    folder.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), folder / "model.pt")
    summary = {
        "run_name": config["run_name"],
        "model": "DeepLog-style next-event LSTM",
        "code_version": git_commit(),
        "split": json.loads((hdfs.REPO_ROOT / config["split_file"]).read_text())["name"],
        "event_ids": sequences.event_ids,
        "tokens": {"pad": deeplog.PAD, "events": "1..%d in event_ids order" % num_events, "end": end},
        "architecture": {"vocab": vocab, **{key: params[key] for key in ("window", "embedding", "hidden", "layers")}},
        "flag_rule": f"flag a block if any actual next event (or END) is outside the top {k} predictions",
        "k": k,
        "training": {**train_cfg, "weighting": params["weighting"], "distinct_pairs": len(train_pairs.targets),
                     "losses": losses},
        "results": results,
        "lookup_rule": lookup,
        "validation_k_sweep": sweep,
        "seconds": round(perf_counter() - started),
    }
    (folder / "model.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"saved {folder}")

    run.summary.update(
        {"k": k, **{f"{part}_{metric}": value for part, row in results.items() for metric, value in row.items()},
         **{f"lookup_{part}_f1": row["f1"] for part, row in lookup.items()}}
    )
    url = None if args.no_upload else upload_model(folder, config)
    if url:
        run.summary["hf_model"] = url
    run.finish()


if __name__ == "__main__":
    main()
