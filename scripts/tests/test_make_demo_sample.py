"""Tests for make_demo_sample.py on a tiny fake HDFS_v1 (no real data needed)."""

import csv
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import make_demo_sample as demo

SEED = 42


def write_fake_dataset(root: Path) -> dict[str, str]:
    """Write HDFS.log, anomaly_label.csv and a matching split file; return the labels."""
    labels = {f"blk_{i}": ("Anomaly" if i % 5 == 0 else "Normal") for i in range(200)}
    labels["blk_-7"] = "Anomaly"  # negative IDs exist in HDFS

    data_dir = root / "HDFS_v1"
    (data_dir / "preprocessed").mkdir(parents=True)
    with (data_dir / "preprocessed/anomaly_label.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["BlockId", "Label"])
        writer.writerows(labels.items())

    # Three lines per block, interleaved across blocks like the real log.
    lines = []
    for step in range(3):
        for i, block_id in enumerate(labels):
            level = "WARN" if step == 1 and i % 3 == 0 else "INFO"
            lines.append(
                f"081109 2036{step:02d} {i} {level} dfs.DataNode: step {step} {block_id}\n"
            )
    (data_dir / "HDFS.log").write_text("".join(lines))

    parts = {part: [] for part in demo.SPLIT_PERCENTAGES}
    for block_id in labels:
        parts[demo.split_part(block_id, SEED)].append(block_id)
    split = {
        "name": "fake",
        "seed": SEED,
        "parts": {
            part: {"blocks": len(ids), "sha256_of_sorted_ids": demo.ids_checksum(ids)}
            for part, ids in parts.items()
        },
    }
    (root / "split.json").write_text(json.dumps(split))
    return labels


def run(root: Path, out: str = "out", **options: int) -> tuple[list[str], list[dict]]:
    argv = ["--data-dir", str(root / "HDFS_v1"), "--split", str(root / "split.json")]
    argv += ["--out-dir", str(root / out)]
    for name, value in options.items():
        argv += [f"--{name.replace('_', '-')}", str(value)]
    demo.main(argv)
    sample = (root / out / "hdfs_demo.log").read_text().splitlines(keepends=True)
    with (root / out / "hdfs_demo_labels.csv").open(newline="") as file:
        rows = list(csv.DictReader(file))
    return sample, rows


@pytest.fixture
def dataset(tmp_path: Path) -> dict[str, str]:
    return write_fake_dataset(tmp_path)


def test_uses_only_test_split_blocks(tmp_path: Path, dataset: dict[str, str]) -> None:
    sample, rows = run(tmp_path, anomalies=3, target_lines=60)

    assert rows
    assert all(demo.split_part(row["BlockId"], SEED) == "test" for row in rows)
    assert {demo.block_id_of(line) for line in sample} == {
        row["BlockId"] for row in rows
    }


def test_takes_whole_blocks_in_original_order(
    tmp_path: Path, dataset: dict[str, str]
) -> None:
    sample, rows = run(tmp_path, anomalies=3, target_lines=60)
    source = (tmp_path / "HDFS_v1/HDFS.log").read_text().splitlines(keepends=True)
    chosen = {row["BlockId"] for row in rows}

    assert sample == [line for line in source if demo.block_id_of(line) in chosen]
    assert all(row["Lines"] == "3" for row in rows)


def test_anomaly_count_and_target_size(tmp_path: Path, dataset: dict[str, str]) -> None:
    sample, rows = run(tmp_path, anomalies=3, target_lines=60)

    assert sum(row["Label"] == "Anomaly" for row in rows) >= 3
    assert all(row["Label"] == dataset[row["BlockId"]] for row in rows)
    assert 60 <= len(sample) < 60 + 3  # stops at the first block past the target


def test_labels_record_warn_lines(tmp_path: Path, dataset: dict[str, str]) -> None:
    sample, rows = run(tmp_path, anomalies=3, target_lines=200)

    assert sum(int(row["WarnLines"]) for row in rows) == sum(
        demo.is_warn(line) for line in sample
    )
    assert any(demo.is_warn(line) for line in sample)


def test_same_seed_gives_same_sample(tmp_path: Path, dataset: dict[str, str]) -> None:
    first = run(tmp_path, out="a", anomalies=3, target_lines=60)
    second = run(tmp_path, out="b", anomalies=3, target_lines=60)
    other_seed = run(tmp_path, out="c", anomalies=3, target_lines=60, seed=7)

    assert first == second
    assert first != other_seed


def test_rejects_labels_that_do_not_match_the_split(
    tmp_path: Path, dataset: dict[str, str]
) -> None:
    extra = next(
        f"blk_{n}"
        for n in range(1000, 2000)
        if demo.split_part(f"blk_{n}", SEED) == "test"
    )
    labels = dict(dataset)
    labels[extra] = "Normal"

    with pytest.raises(ValueError, match="don't match"):
        demo.load_test_blocks(labels, json.loads((tmp_path / "split.json").read_text()))


def test_rejects_more_anomalies_than_available(
    tmp_path: Path, dataset: dict[str, str]
) -> None:
    with pytest.raises(ValueError, match="anomalous test blocks"):
        run(tmp_path, anomalies=1000)


def test_missing_data_exits_with_a_message(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="Download and unzip HDFS_v1"):
        demo.main(["--data-dir", str(tmp_path / "nowhere")])
