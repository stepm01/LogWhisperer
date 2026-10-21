"""Tests for the Drain3 HDFS experiment."""

from pathlib import Path

import pytest

from run_experiment import run_experiment


def test_run_experiment_groups_similar_lines(tmp_path: Path) -> None:
    sample = tmp_path / "sample.log"
    sample.write_text(
        "081109 203518 143 INFO dfs.DataNode$DataXceiver: "
        "Receiving block blk_111 src: /10.0.0.1:50010\n"
        "081109 203519 144 INFO dfs.DataNode$DataXceiver: "
        "Receiving block blk_222 src: /10.0.0.2:50010\n\n"
        "081109 203520 145 INFO dfs.FSDataset: "
        "Deleting block blk_333 file /tmp/blk_333\n",
        encoding="utf-8",
    )

    result = run_experiment(sample)

    assert result.lines_read == 4
    assert result.lines_processed == 3
    assert result.blank_lines == 1
    assert result.template_count == 2
    assert [template.size for template in result.templates] == [2, 1]


def test_run_experiment_rejects_missing_input(tmp_path: Path) -> None:
    missing_sample = tmp_path / "missing.log"

    with pytest.raises(FileNotFoundError, match="Input file not found"):
        run_experiment(missing_sample)
