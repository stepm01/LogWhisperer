"""Fine-tune a small open model with LoRA to write our OpenSearch queries (#151, US-10-T-2).

The model learns the job the API model does in the app's query step: given the
app's system prompt and a question, return a ``GeneratedQuery`` JSON object. It
trains on the verified pairs from #150 (``training/pairs/``).

Training runs on a free Kaggle or Colab GPU (#137). Our GitHub repository is
private, so the notebook gets this script, the config and the pairs from the
team's private Hugging Face repository:

    # 1. On a laptop with HF_TOKEN in .env: upload the bundle.
    python training/finetune.py bundle --config training/configs/query_lora_qwen25_coder_1p5b.yaml

    # 2. In training/kaggle_finetune.ipynb (GPU): download the bundle and train.
    python finetune.py train --config config.yaml --pairs pairs

    # 3. Back on the laptop, with OpenSearch running: score the predictions.
    python training/score_finetune.py --run <run_name>

This file must run on its own in the notebook, so it imports nothing from this
repository. torch, transformers and peft are imported inside ``train`` only, so
the tests and CI need no GPU or model download. See training/README.md.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
IGNORE = -100  # label for tokens that don't count toward the loss
BUNDLE_CONFIG = "config.yaml"
REQUIREMENTS = "requirements-finetune.txt"
PAIR_FILES = ("train.jsonl", "validation.jsonl")

REQUIRED_KEYS = (
    "run_name",
    "base_model",
    "seed",
    "lora.r",
    "lora.alpha",
    "lora.dropout",
    "lora.target_modules",
    "train.epochs",
    "train.batch_size",
    "train.grad_accumulation",
    "train.learning_rate",
    "train.warmup_ratio",
    "train.max_length",
    "train.max_new_tokens",
    "logging.wandb_project",
    "output.hf_repo",
)


class ConfigError(ValueError):
    """The config is missing a required key."""


class ExampleTooLong(ValueError):
    """A pair has more tokens than ``train.max_length``."""


# --- Config and pairs ----------------------------------------------------------


def load_config(path: Path) -> dict[str, Any]:
    """Read a run config and check every required key is there."""
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ConfigError(f"{path} is not a YAML mapping.")
    for dotted in REQUIRED_KEYS:
        node: Any = config
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                raise ConfigError(f"Missing config key: {dotted}")
            node = node[part]
    return config


def load_pairs(path: Path) -> list[dict[str, Any]]:
    """One pair per JSON line, as written by training/pairs.py."""
    with Path(path).open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


# --- Training examples ---------------------------------------------------------


def build_example(pair: dict[str, Any], tokenizer: Any, max_length: int) -> dict[str, list[int]]:
    """Token IDs for one pair, with labels only on the answer's tokens.

    The text comes from the tokenizer's own chat template, so training matches
    what the model sees when it is asked a question. The prompt part (system
    prompt and question, up to the start of the answer) gets IGNORE labels.
    """
    messages = pair["messages"]
    if not messages or messages[-1]["role"] != "assistant":
        raise ValueError(f"Pair {pair['id']} doesn't end with the target answer.")
    prompt = tokenizer.apply_chat_template(
        messages[:-1], tokenize=False, add_generation_prompt=True
    )
    full = tokenizer.apply_chat_template(messages, tokenize=False)
    if not full.startswith(prompt):
        raise ValueError(
            f"Pair {pair['id']}: the chat template doesn't put the answer after the prompt."
        )
    prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    answer_ids = tokenizer(full[len(prompt) :], add_special_tokens=False)["input_ids"]
    input_ids = list(prompt_ids) + list(answer_ids)
    if len(input_ids) > max_length:
        raise ExampleTooLong(
            f"Pair {pair['id']} has {len(input_ids)} tokens, more than max_length {max_length}."
        )
    return {"input_ids": input_ids, "labels": [IGNORE] * len(prompt_ids) + list(answer_ids)}


def pad_batch(examples: Sequence[dict[str, list[int]]], pad_id: int) -> dict[str, list[list[int]]]:
    """Right-pad a batch; padding gets no attention and no labels."""
    width = max(len(example["input_ids"]) for example in examples)
    batch: dict[str, list[list[int]]] = {"input_ids": [], "attention_mask": [], "labels": []}
    for example in examples:
        missing = width - len(example["input_ids"])
        batch["input_ids"].append(example["input_ids"] + [pad_id] * missing)
        batch["attention_mask"].append([1] * len(example["input_ids"]) + [0] * missing)
        batch["labels"].append(example["labels"] + [IGNORE] * missing)
    return batch


# --- Hugging Face uploads ------------------------------------------------------


def _hf_api(api: Any = None) -> Any:
    """The given API object, or a real one when HF_TOKEN is set; None otherwise."""
    if api is not None:
        return api
    token = os.environ.get("HF_TOKEN")
    if not token:
        return None
    from huggingface_hub import HfApi

    return HfApi(token=token)


def _repo(config: dict[str, Any]) -> str:
    return os.environ.get("HF_REPO") or config["output"]["hf_repo"]


def upload_bundle(config_path: Path, config: dict[str, Any], pairs_dir: Path, api: Any = None) -> str | None:
    """Upload what the notebook needs to ``bundles/<run_name>/``; None without HF_TOKEN."""
    api = _hf_api(api)
    if api is None:
        return None
    missing = [name for name in PAIR_FILES if not (pairs_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"{pairs_dir} has no {', '.join(missing)}; run training/pairs.py.")
    path_in_repo = f"bundles/{config['run_name']}"
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        shutil.copy(HERE / "finetune.py", root / "finetune.py")
        shutil.copy(HERE / REQUIREMENTS, root / REQUIREMENTS)
        shutil.copy(config_path, root / BUNDLE_CONFIG)
        (root / "pairs").mkdir()
        for name in PAIR_FILES:
            shutil.copy(pairs_dir / name, root / "pairs" / name)
        api.upload_folder(
            repo_id=_repo(config),
            folder_path=str(root),
            path_in_repo=path_in_repo,
            commit_message=f"Bundle for {config['run_name']}",
        )
    return f"https://huggingface.co/{_repo(config)}/tree/main/{path_in_repo}"


def upload_run(folder: Path, config: dict[str, Any], api: Any = None) -> str | None:
    """Upload the run folder to ``<run_name>/``; None (kept local) without HF_TOKEN."""
    api = _hf_api(api)
    if api is None:
        print(f"No HF_TOKEN: the run is kept at {folder}, not uploaded.")
        return None
    api.upload_folder(
        repo_id=_repo(config),
        folder_path=str(folder),
        path_in_repo=config["run_name"],
        commit_message=f"Add {config['run_name']}",
    )
    url = f"https://huggingface.co/{_repo(config)}/tree/main/{config['run_name']}"
    print(f"Uploaded to {url}")
    return url


# --- Training (GPU notebook) ---------------------------------------------------


def start_wandb(config: dict[str, Any], folder: Path) -> Any:
    """Log to the team's W&B project. Without a key, keep the run offline to sync later."""
    import wandb

    if not os.environ.get("WANDB_API_KEY") and not os.environ.get("WANDB_MODE"):
        os.environ["WANDB_MODE"] = "offline"
        print("No WANDB_API_KEY: logging offline. Sync later with `wandb sync`.")
    return wandb.init(
        entity=os.environ.get("WANDB_ENTITY") or config["logging"].get("wandb_entity"),
        project=config["logging"]["wandb_project"],
        name=config["run_name"],
        config=config,
        dir=str(folder),
    )


def train(config: dict[str, Any], pairs_dir: Path, out_dir: Path, *, upload: bool = True) -> Path:
    """Train the LoRA adapter, predict the validation pairs and save (and upload) the run."""
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        get_linear_schedule_with_warmup,
    )

    started = time.perf_counter()
    settings, lora = config["train"], config["lora"]
    seed = config["seed"]
    random.seed(seed)
    torch.manual_seed(seed)
    device = (
        "cuda"
        if torch.cuda.is_available()
        else "mps"
        if torch.backends.mps.is_available()
        else "cpu"
    )
    use_fp16 = device == "cuda"  # T4s have no bfloat16; fp16 autocast with a loss scaler

    tokenizer = AutoTokenizer.from_pretrained(config["base_model"])
    pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
    train_pairs = load_pairs(pairs_dir / "train.jsonl")
    val_pairs = load_pairs(pairs_dir / "validation.jsonl")
    max_length = settings["max_length"]
    train_examples = [build_example(pair, tokenizer, max_length) for pair in train_pairs]
    val_examples = [build_example(pair, tokenizer, max_length) for pair in val_pairs]

    model = AutoModelForCausalLM.from_pretrained(config["base_model"], dtype=torch.float32)
    model.to(device)
    if settings.get("gradient_checkpointing", True):
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    model = get_peft_model(
        model,
        LoraConfig(
            r=lora["r"],
            lora_alpha=lora["alpha"],
            lora_dropout=lora["dropout"],
            target_modules=list(lora["target_modules"]),
            task_type="CAUSAL_LM",
        ),
    )
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)

    out_dir.mkdir(parents=True, exist_ok=True)
    run = start_wandb(config, out_dir)
    batch_size, accumulation = settings["batch_size"], settings["grad_accumulation"]
    batches_per_epoch = math.ceil(len(train_examples) / batch_size)
    steps_per_epoch = math.ceil(batches_per_epoch / accumulation)
    total_steps = steps_per_epoch * settings["epochs"]
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=settings["learning_rate"]
    )
    scheduler = get_linear_schedule_with_warmup(
        optimizer, int(total_steps * settings["warmup_ratio"]), total_steps
    )
    scaler = torch.amp.GradScaler("cuda", enabled=use_fp16)

    def tensors(examples: Sequence[dict[str, list[int]]]) -> dict[str, Any]:
        return {
            key: torch.tensor(value, device=device)
            for key, value in pad_batch(examples, pad_id).items()
        }

    def loss_of(batch: dict[str, Any]) -> Any:
        with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=use_fp16):
            return model(**batch).loss

    def validation_loss() -> float:
        model.eval()
        with torch.no_grad():
            losses = [loss_of(tensors([example])).item() for example in val_examples]
        model.train()
        return sum(losses) / len(losses)

    step, train_loss, val_loss = 0, float("nan"), float("nan")
    model.train()
    for epoch in range(settings["epochs"]):
        order = list(range(len(train_examples)))
        random.Random(seed + epoch).shuffle(order)
        running, counted = 0.0, 0
        for index in range(batches_per_epoch):
            batch = [train_examples[i] for i in order[index * batch_size : (index + 1) * batch_size]]
            loss = loss_of(tensors(batch))
            scaler.scale(loss / accumulation).backward()
            running += loss.item()
            counted += 1
            if (index + 1) % accumulation == 0 or index + 1 == batches_per_epoch:
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad(set_to_none=True)
                scheduler.step()
                step += 1
                train_loss = running / counted
                run.log({"train/loss": train_loss, "train/lr": scheduler.get_last_lr()[0]}, step=step)
                running, counted = 0.0, 0
        val_loss = validation_loss()
        run.log({"validation/loss": val_loss, "epoch": epoch + 1}, step=step)
        print(f"epoch {epoch + 1}: train loss {train_loss:.4f}, validation loss {val_loss:.4f}")

    predictions = predict(model, tokenizer, val_pairs, settings["max_new_tokens"], device, use_fp16)
    hours = (time.perf_counter() - started) / 3600
    metrics = {
        "run_name": config["run_name"],
        "base_model": config["base_model"],
        "train_pairs": len(train_pairs),
        "validation_pairs": len(val_pairs),
        "trainable_parameters": trainable,
        "optimizer_steps": step,
        "final_train_loss": train_loss,
        "final_validation_loss": val_loss,
        "device": device,
        "gpu_name": torch.cuda.get_device_name(0) if device == "cuda" else None,
        "gpu_hours": round(hours, 3) if device == "cuda" else 0.0,
        "wall_hours": round(hours, 3),
    }
    folder = out_dir / config["run_name"]
    save_run(folder, model, config, predictions, metrics)
    run.summary.update(metrics)
    url = upload_run(folder, config) if upload else None
    if url:
        run.summary["hf_model"] = url
    run.finish()
    return folder


def predict(
    model: Any,
    tokenizer: Any,
    pairs: Sequence[dict[str, Any]],
    max_new_tokens: int,
    device: str,
    use_fp16: bool,
) -> list[dict[str, str]]:
    """Greedy-decode the model's raw answer for each pair's prompt."""
    import torch

    model.eval()
    predictions = []
    for pair in pairs:
        prompt = tokenizer.apply_chat_template(
            pair["messages"][:-1], tokenize=False, add_generation_prompt=True
        )
        inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(device)
        with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.float16, enabled=use_fp16):
            output = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                use_cache=True,
                pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
            )
        answer = tokenizer.decode(output[0, inputs["input_ids"].shape[1] :], skip_special_tokens=True)
        predictions.append({"id": pair["id"], "output": answer})
    return predictions


def save_run(
    folder: Path,
    model: Any,
    config: dict[str, Any],
    predictions: Sequence[dict[str, str]],
    metrics: dict[str, Any],
) -> None:
    """Write the adapter, the config, predictions.jsonl and metrics.json to one folder."""
    folder.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(folder))
    (folder / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    with (folder / "predictions.jsonl").open("w", encoding="utf-8") as file:
        for prediction in predictions:
            file.write(json.dumps(prediction, ensure_ascii=False) + "\n")
    (folder / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")


# --- Command -------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    bundle = commands.add_parser("bundle", help="upload the script, config and pairs to Hugging Face")
    bundle.add_argument("--config", type=Path, required=True)
    bundle.add_argument("--pairs", type=Path, default=HERE / "pairs")
    run = commands.add_parser("train", help="train on a GPU and upload the run")
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--pairs", type=Path, required=True)
    run.add_argument("--out", type=Path, default=Path("runs"))
    run.add_argument("--no-upload", action="store_true", help="keep the run local")
    args = parser.parse_args(argv)

    env = REPO_ROOT / ".env"
    if env.is_file():
        try:
            from dotenv import load_dotenv

            load_dotenv(env)
        except ImportError:
            pass

    config = load_config(args.config)
    if args.command == "bundle":
        url = upload_bundle(args.config, config, args.pairs)
        if url is None:
            print("HF_TOKEN is not set, so nothing was uploaded.")
            return 1
        print(f"Bundle uploaded to {url}")
        return 0
    folder = train(config, args.pairs, args.out, upload=not args.no_upload)
    print(f"Run saved to {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
