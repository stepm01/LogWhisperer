"""Offline regression tests for the spike's input and query preparation."""

from pathlib import Path

import pytest
from spike import build_queries, read_lines, run_experiment


def test_read_lines_preserves_positions_and_raw_text(tmp_path: Path) -> None:
    sample = tmp_path / "hdfs.log"
    raw = (
        "081109 203615 148 INFO dfs.DataNode$PacketResponder: Receiving blk_-123\r\n"
        "invalid HDFS line\n"
        "\n"
        "081109 203616 149 WARN dfs.DataNode: timeout\n"
    )
    sample.write_bytes(raw.encode())

    lines = read_lines(sample, limit=3, file_id="test-file")

    assert [line.line_no for line in lines] == [1, 2, 3]
    assert [line.file_id for line in lines] == ["test-file"] * 3
    assert [line.parsed for line in lines] == [True, False, False]
    assert [line.raw for line in lines] == raw.splitlines(keepends=True)[:3]
    assert lines[0].model_dump(mode="json")["timestamp"] == "2008-11-09T20:36:15"
    assert lines[0].block_ids == ["blk_-123"]
    assert lines[1].timestamp is None
    assert lines[1].message is None
    assert lines[2].raw == "\n"


@pytest.mark.parametrize("limit", [0, -1])
def test_read_lines_rejects_nonpositive_limit(tmp_path: Path, limit: int) -> None:
    with pytest.raises(ValueError, match="limit must be at least 1"):
        read_lines(tmp_path / "missing.log", limit, "test-file")


@pytest.mark.parametrize("content", ["", "not HDFS\n"])
def test_experiment_rejects_unusable_input_before_connecting(
    tmp_path: Path, content: str
) -> None:
    sample = tmp_path / "hdfs.log"
    sample.write_text(content)

    with pytest.raises(ValueError, match="at least one valid HDFS timestamp"):
        run_experiment(sample, limit=5000, url="http://localhost:1")


def test_queries_use_file_scope_and_exact_totals() -> None:
    queries = build_queries("test-file", "2008-11-09T20:36:15", "2008-11-09T20:37:15")

    for query in queries.values():
        assert query["query"]["bool"]["filter"][0] == {"term": {"file_id": "test-file"}}
        assert query["track_total_hits"] is True
        assert query["sort"] == [{"line_no": "asc"}]
    assert queries["keyword"]["query"]["bool"]["must"] == [
        {"multi_match": {"query": "Receiving", "fields": ["message", "raw"]}}
    ]
    assert {"term": {"level": "WARN"}} in queries["level"]["query"]["bool"]["filter"]
    assert queries["time_range"]["query"]["bool"]["filter"][1] == {
        "range": {
            "timestamp": {"gte": "2008-11-09T20:36:15", "lte": "2008-11-09T20:37:15"}
        }
    }
    errors = queries["errors_per_minute"]
    assert errors["size"] == 0
    assert {"term": {"level": "ERROR"}} in errors["query"]["bool"]["filter"]
    assert errors["aggs"]["errors_per_minute"]["date_histogram"] == {
        "field": "timestamp",
        "fixed_interval": "1m",
        "time_zone": "UTC",
        "min_doc_count": 1,
    }
