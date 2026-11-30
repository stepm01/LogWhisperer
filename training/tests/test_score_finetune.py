"""Tests for scoring the fine-tuned model's predictions (US-10-T-2); no OpenSearch."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

TRAINING = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRAINING))

import pairs  # noqa: E402
import score_finetune  # noqa: E402
from app.ask.guard import guard_query  # noqa: E402

VALIDATION_PAIRS = [
    json.loads(line)
    for line in (TRAINING / "pairs" / "validation.jsonl").read_text().splitlines()
    if line.strip()
]
FILE_ID = "file-1"


def first(answer_type):
    return next(p for p in VALIDATION_PAIRS if p["answer_type"] == answer_type)


COUNT = first("count")
UNSUPPORTED = first(None)


def target(pair):
    return pair["messages"][2]["content"]


def output(status="ok", answer_type="count", query=None, explanation="x"):
    return json.dumps(
        {
            "status": status,
            "answer_type": answer_type,
            "query_json": json.dumps(query if query is not None else {}),
            "explanation": explanation,
        }
    )


def key(body):
    """A guarded body without its file scope, so any file_id matches."""
    inner = body["query"]["bool"].get("must")
    return json.dumps([inner, body.get("aggs"), body.get("sort"), body.get("size")], sort_keys=True)


class FakeSearch:
    """Returns the verified count only for the pair's own (guarded) query."""

    def __init__(self, pair, fail=False):
        self.right = key(guard_query(json.loads(pairs.target_of(pair)["query_json"]), FILE_ID))
        self.expected = pair["expected"]
        self.fail = fail
        self.calls = 0

    def __call__(self, body):
        self.calls += 1
        if self.fail:
            raise RuntimeError("search_phase_execution_exception")
        value = self.expected if key(body) == self.right else self.expected + 1
        return {"hits": {"total": {"value": value}, "hits": []}}


# 5 ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        '{"status": "unsupported", "answer_type": null, "query_json": "{}", "explanation": "no"}',
        '```json\n{"status": "unsupported", "answer_type": null, "query_json": "{}", "explanation": "no"}\n```',
        'Here it is: {"status": "unsupported", "answer_type": null, "query_json": "{}", "explanation": "no"} done',
    ],
)
def test_US_10_T_2_output_parses_as_a_generated_query_with_or_without_text_around_it(text):
    parsed = score_finetune.parse_output(text)
    assert parsed is not None and parsed.status == "unsupported"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "I can't help with that.",
        '{"status": "ok", "answer_type": "count", "query_json": "{}"',
        '{"status": "maybe", "answer_type": null, "query_json": "{}", "explanation": "x"}',
        '{"answer_type": "count"}',
    ],
)
def test_US_10_T_2_malformed_output_is_none_not_a_crash(text):
    assert score_finetune.parse_output(text) is None


# 6 ---------------------------------------------------------------------------


def test_US_10_T_2_the_targets_own_query_is_right():
    search = FakeSearch(COUNT)
    result = score_finetune.score_prediction(COUNT, target(COUNT), FILE_ID, search)
    assert (result["valid_json"], result["passes_guard"], result["correct"]) == (True, True, True)
    assert search.calls == 1


def test_US_10_T_2_a_safe_query_with_the_wrong_result_is_wrong():
    query = {"query": {"match_all": {}}, "size": 0}
    result = score_finetune.score_prediction(COUNT, output(query=query), FILE_ID, FakeSearch(COUNT))
    assert (result["valid_json"], result["passes_guard"], result["correct"]) == (True, True, False)
    assert "expected" in result["reason"]


def test_US_10_T_2_the_wrong_answer_type_is_wrong_without_searching():
    search = FakeSearch(COUNT)
    wrong = json.loads(target(COUNT)) | {"answer_type": "lines"}
    result = score_finetune.score_prediction(COUNT, json.dumps(wrong), FILE_ID, search)
    assert result["passes_guard"] and not result["correct"]
    assert search.calls == 0


def test_US_10_T_2_unsupported_is_right_only_for_an_unsupported_pair():
    unsupported = output("unsupported", None, explanation="The logs can't say.")
    right = score_finetune.score_prediction(UNSUPPORTED, unsupported, FILE_ID, FakeSearch(COUNT))
    assert right["correct"] and right["passes_guard"]
    wrong = score_finetune.score_prediction(COUNT, unsupported, FILE_ID, FakeSearch(COUNT))
    assert wrong["passes_guard"] and not wrong["correct"]
    answered = score_finetune.score_prediction(UNSUPPORTED, target(COUNT), FILE_ID, FakeSearch(COUNT))
    assert not answered["correct"]


# 7 ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "query_json",
    [
        json.dumps({"query": {"script": {"script": "1"}}}),
        json.dumps({"query": {"term": {"file_id": "other"}}}),
        "not json",
    ],
)
def test_US_10_T_2_an_unsafe_or_unreadable_query_fails_the_guard_without_searching(query_json):
    search = FakeSearch(COUNT)
    text = json.dumps(
        {"status": "ok", "answer_type": "count", "query_json": query_json, "explanation": "x"}
    )
    result = score_finetune.score_prediction(COUNT, text, FILE_ID, search)
    assert (result["valid_json"], result["passes_guard"], result["correct"]) == (True, False, False)
    assert result["reason"].startswith("guard:")
    assert search.calls == 0


def test_US_10_T_2_a_search_failure_is_a_wrong_answer_not_a_crash():
    result = score_finetune.score_prediction(COUNT, target(COUNT), FILE_ID, FakeSearch(COUNT, fail=True))
    assert result["passes_guard"] and not result["correct"]
    assert result["reason"].startswith("search failed: RuntimeError")


def test_US_10_T_2_a_result_that_doesnt_fit_the_answer_type_is_wrong():
    agg = first("aggregation")
    two_aggs = {
        "size": 0,
        "aggs": {"a": {"terms": {"field": "level"}}, "b": {"terms": {"field": "component"}}},
    }
    text = output(answer_type="aggregation", query=two_aggs)
    result = score_finetune.score_prediction(agg, text, FILE_ID, lambda body: {"aggregations": {}})
    assert result["passes_guard"] and not result["correct"]
    assert result["reason"].startswith("search failed")


# 8 ---------------------------------------------------------------------------


def test_US_10_T_2_summary_gives_each_rate_overall_and_per_answer_type():
    results = [
        {"answer_type": "count", "valid_json": True, "passes_guard": True, "correct": True},
        {"answer_type": "count", "valid_json": True, "passes_guard": False, "correct": False},
        {"answer_type": "unsupported", "valid_json": False, "passes_guard": False, "correct": False},
        {"answer_type": "unsupported", "valid_json": True, "passes_guard": True, "correct": True},
    ]
    summary = score_finetune.summarize(results)
    assert summary["total"] == 4
    assert (summary["valid_json"], summary["passes_guard"], summary["correct"]) == (3, 2, 2)
    assert summary["valid_json_rate"] == 0.75 and summary["correct_rate"] == 0.5
    assert summary["by_answer_type"]["count"] == {
        "total": 2,
        "valid_json": 2,
        "valid_json_rate": 1.0,
        "passes_guard": 1,
        "passes_guard_rate": 0.5,
        "correct": 1,
        "correct_rate": 0.5,
    }


class FakeRunner:
    def __init__(self, search):
        self.search_fn = search
        self.indexed = None
        self.cleaned = False

    def index(self, file_id, lines):
        self.indexed = file_id

    def search(self, body):
        return self.search_fn(body)

    def cleanup(self, file_id):
        self.cleaned = file_id == self.indexed


def sample(tmp_path):
    path = tmp_path / "sample.log"
    path.write_text(
        "081109 203615 148 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_1 terminating\n"
    )
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_US_10_T_2_main_writes_the_rates_to_training_results(tmp_path, capsys):
    path, sha = sample(tmp_path)
    validation = tmp_path / "validation.jsonl"
    validation.write_text(json.dumps(COUNT) + "\n" + json.dumps(UNSUPPORTED) + "\n")
    predictions = tmp_path / "predictions.jsonl"
    predictions.write_text(json.dumps({"id": COUNT["id"], "output": target(COUNT)}) + "\n")
    runner = FakeRunner(FakeSearch(COUNT))
    code = score_finetune.main(
        [
            "--run", "demo-run",
            "--predictions", str(predictions),
            "--pairs", str(validation),
            "--sample", str(path),
            "--out-dir", str(tmp_path / "results"),
        ],
        runner=runner,
        expected_sha256=sha,
    )
    assert code == 0
    assert runner.cleaned
    report = json.loads((tmp_path / "results" / "demo-run_validation.json").read_text())
    # The unsupported pair has no prediction, so it counts as invalid.
    assert (report["total"], report["valid_json"], report["passes_guard"], report["correct"]) == (2, 1, 1, 1)
    assert set(report["by_answer_type"]) == {"count", "unsupported"}
    assert "| demo-run | 1/2 (50%) | 1/2 (50%) | 1/2 (50%) |" in capsys.readouterr().out


def test_US_10_T_2_a_missing_predictions_file_exits_1_before_opensearch(tmp_path):
    path, sha = sample(tmp_path)
    runner = FakeRunner(FakeSearch(COUNT))
    code = score_finetune.main(
        ["--run", "demo-run", "--predictions", str(tmp_path / "nope.jsonl"), "--sample", str(path)],
        runner=runner,
        expected_sha256=sha,
    )
    assert code == 1
    assert runner.indexed is None
