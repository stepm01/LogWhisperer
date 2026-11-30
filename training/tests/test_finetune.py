"""Tests for the LoRA fine-tuning script (US-10-T-2); no GPU, model download or keys."""

import json
import sys
from pathlib import Path

import pytest
import yaml

TRAINING = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRAINING))

import finetune  # noqa: E402

CONFIG = TRAINING / "configs" / "query_lora_qwen25_coder_1p5b.yaml"
PAIRS_DIR = TRAINING / "pairs"


class FakeTokenizer:
    """A chat template with visible markers and one token per character."""

    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=False):
        assert tokenize is False
        text = "".join(f"<{m['role']}>{m['content']}</{m['role']}>" for m in messages)
        return text + ("<assistant>" if add_generation_prompt else "")

    def __call__(self, text, add_special_tokens=True):
        assert add_special_tokens is False
        return {"input_ids": [ord(c) for c in text]}


class BrokenTemplate(FakeTokenizer):
    """Puts the generation prompt somewhere the full conversation doesn't."""

    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=False):
        text = super().apply_chat_template(messages, tokenize, add_generation_prompt)
        return text.replace("<assistant>", "<bot>") if add_generation_prompt else text


def pair(answer='{"status": "ok"}', question="How many lines?"):
    return {
        "id": "count-0",
        "messages": [
            {"role": "system", "content": "You write queries."},
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ],
    }


def decode(ids):
    return "".join(chr(i) for i in ids)


class FakeApi:
    """Records each upload_folder call and the files that were in the folder."""

    def __init__(self):
        self.calls = []

    def upload_folder(self, *, repo_id, folder_path, path_in_repo, commit_message):
        root = Path(folder_path)
        files = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
        self.calls.append({"repo_id": repo_id, "path_in_repo": path_in_repo, "files": files})


# 1 ---------------------------------------------------------------------------


def test_US_10_T_2_only_the_answer_tokens_have_labels():
    example = finetune.build_example(pair(), FakeTokenizer(), max_length=10_000)
    ids, labels = example["input_ids"], example["labels"]
    assert len(ids) == len(labels)
    answered = [i for i, label in zip(ids, labels) if label != finetune.IGNORE]
    assert decode(answered) == '{"status": "ok"}</assistant>'
    prompt = decode(ids[: labels.index(answered[0])])
    assert prompt.endswith("<user>How many lines?</user><assistant>")
    assert all(label == finetune.IGNORE for label in labels[: len(prompt)])


def test_US_10_T_2_examples_build_from_the_150_pairs_with_the_apps_prompt():
    first = finetune.load_pairs(PAIRS_DIR / "train.jsonl")[0]
    example = finetune.build_example(first, FakeTokenizer(), max_length=100_000)
    labelled = [i for i, label in zip(example["input_ids"], example["labels"]) if label != -100]
    assert decode(labelled) == first["messages"][2]["content"] + "</assistant>"
    assert decode(example["input_ids"]).startswith("<system>" + first["messages"][0]["content"])


def test_US_10_T_2_a_template_that_moves_the_answer_is_rejected():
    with pytest.raises(ValueError, match="count-0"):
        finetune.build_example(pair(), BrokenTemplate(), max_length=10_000)


def test_US_10_T_2_padding_gets_no_attention_or_labels():
    batch = finetune.pad_batch(
        [{"input_ids": [5, 6, 7], "labels": [-100, 6, 7]}, {"input_ids": [8], "labels": [8]}],
        pad_id=0,
    )
    assert batch["input_ids"] == [[5, 6, 7], [8, 0, 0]]
    assert batch["attention_mask"] == [[1, 1, 1], [1, 0, 0]]
    assert batch["labels"] == [[-100, 6, 7], [8, -100, -100]]


# 2 ---------------------------------------------------------------------------


def test_US_10_T_2_a_too_long_example_stops_with_the_pair_named():
    example = pair(question="x" * 500)
    length = len(finetune.build_example(example, FakeTokenizer(), 10_000)["input_ids"])
    with pytest.raises(finetune.ExampleTooLong, match=r"count-0 has \d+ tokens"):
        finetune.build_example(example, FakeTokenizer(), max_length=length - 1)
    assert finetune.build_example(example, FakeTokenizer(), max_length=length)


# 3 ---------------------------------------------------------------------------


def test_US_10_T_2_the_config_loads_with_model_lora_and_training_settings():
    config = finetune.load_config(CONFIG)
    assert config["base_model"] == "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    assert config["lora"]["r"] > 0 and config["lora"]["target_modules"]
    assert config["train"]["max_length"] >= 2048
    assert config["output"]["hf_repo"] == "logwhisperer-models/logwhisperer"


@pytest.mark.parametrize("missing", ["base_model", "lora.r", "train.max_length", "output.hf_repo"])
def test_US_10_T_2_a_missing_config_key_is_named(tmp_path, missing):
    config = yaml.safe_load(CONFIG.read_text())
    *parents, last = missing.split(".")
    node = config
    for part in parents:
        node = node[part]
    del node[last]
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(finetune.ConfigError, match=f"Missing config key: {missing}"):
        finetune.load_config(path)


# 4 ---------------------------------------------------------------------------


def test_US_10_T_2_bundle_uploads_exactly_the_script_config_requirements_and_pairs(monkeypatch):
    monkeypatch.delenv("HF_REPO", raising=False)
    api = FakeApi()
    config = finetune.load_config(CONFIG)
    url = finetune.upload_bundle(CONFIG, config, PAIRS_DIR, api=api)
    assert api.calls == [
        {
            "repo_id": "logwhisperer-models/logwhisperer",
            "path_in_repo": f"bundles/{config['run_name']}",
            "files": [
                "config.yaml",
                "finetune.py",
                "pairs/train.jsonl",
                "pairs/validation.jsonl",
                "requirements-finetune.txt",
            ],
        }
    ]
    assert url.endswith(f"/tree/main/bundles/{config['run_name']}")


def test_US_10_T_2_bundle_without_hf_token_exits_1_and_uploads_nothing(monkeypatch, capsys):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr(finetune, "REPO_ROOT", Path("/nonexistent"))  # no .env to load
    assert finetune.main(["bundle", "--config", str(CONFIG)]) == 1
    assert "HF_TOKEN is not set" in capsys.readouterr().out


def test_US_10_T_2_bundle_needs_both_pair_files(tmp_path):
    (tmp_path / "train.jsonl").write_text("{}\n")
    with pytest.raises(FileNotFoundError, match="validation.jsonl"):
        finetune.upload_bundle(CONFIG, finetune.load_config(CONFIG), tmp_path, api=FakeApi())


# 9 ---------------------------------------------------------------------------


class FakeModel:
    def save_pretrained(self, folder):
        Path(folder, "adapter_model.safetensors").write_bytes(b"weights")
        Path(folder, "adapter_config.json").write_text("{}")


def saved_run(tmp_path):
    config = finetune.load_config(CONFIG)
    folder = tmp_path / config["run_name"]
    finetune.save_run(
        folder,
        FakeModel(),
        config,
        [{"id": "count-4", "output": '{"status": "ok"}'}],
        {"gpu_hours": 0.25, "base_model": config["base_model"]},
    )
    return config, folder


def test_US_10_T_2_the_run_folder_is_uploaded_under_the_run_name(tmp_path, monkeypatch):
    monkeypatch.delenv("HF_REPO", raising=False)
    config, folder = saved_run(tmp_path)
    api = FakeApi()
    url = finetune.upload_run(folder, config, api=api)
    assert api.calls == [
        {
            "repo_id": "logwhisperer-models/logwhisperer",
            "path_in_repo": config["run_name"],
            "files": [
                "adapter_config.json",
                "adapter_model.safetensors",
                "config.yaml",
                "metrics.json",
                "predictions.jsonl",
            ],
        }
    ]
    assert url.endswith(f"/tree/main/{config['run_name']}")
    assert json.loads((folder / "metrics.json").read_text())["gpu_hours"] == 0.25
    assert json.loads((folder / "predictions.jsonl").read_text()) == {
        "id": "count-4",
        "output": '{"status": "ok"}',
    }


def test_US_10_T_2_without_hf_token_the_run_stays_local(tmp_path, monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    config, folder = saved_run(tmp_path)
    assert finetune.upload_run(folder, config) is None
    assert (folder / "predictions.jsonl").is_file()
