"""Tests for the training-pair builder (US-10-T-1); made-up logs, no OpenSearch."""

import hashlib
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pytest

TRAINING = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TRAINING))
sys.path.insert(0, str(TRAINING.parent / "backend"))

import pairs  # noqa: E402
from app.ask.guard import guard_query  # noqa: E402
from app.ask.prompt import EXAMPLES, SYSTEM_PROMPT, user_message  # noqa: E402
from app.ask.query_agent import GeneratedQuery  # noqa: E402
from app.parsing import parse_line  # noqa: E402

PAIRS_DIR = Path(pairs.__file__).resolve().parent / "pairs"

# (day, time, level, component, message): two days, two levels, four components.
LINES = [
    (
        "081109",
        "203615",
        "INFO",
        "dfs.DataNode$PacketResponder",
        "PacketResponder 1 for block blk_1 terminating",
    ),
    (
        "081109",
        "203620",
        "INFO",
        "dfs.DataNode$DataXceiver",
        "Served block blk_1 to /10.0.0.1",
    ),
    (
        "081109",
        "203700",
        "WARN",
        "dfs.DataNode$DataXceiver",
        "Got exception while serving blk_2 to /10.0.0.2",
    ),
    (
        "081109",
        "210000",
        "INFO",
        "dfs.FSDataset",
        "Deleting block blk_2 file /data/blk_2",
    ),
    (
        "081109",
        "210500",
        "WARN",
        "dfs.DataNode$DataXceiver",
        "Got exception while serving blk_3 to /10.0.0.3",
    ),
    (
        "081109",
        "211000",
        "INFO",
        "dfs.DataNode$PacketResponder",
        "PacketResponder 2 for block blk_3 terminating",
    ),
    (
        "081110",
        "010000",
        "INFO",
        "dfs.FSNamesystem",
        "BLOCK* ask 10.0.0.1 to replicate blk_1 to 10.0.0.4",
    ),
    (
        "081110",
        "013000",
        "INFO",
        "dfs.DataNode$DataXceiver",
        "Served block blk_3 to /10.0.0.5",
    ),
    (
        "081110",
        "020000",
        "WARN",
        "dfs.FSDataset",
        "Unexpected error trying to delete block blk_4",
    ),
    (
        "081110",
        "020500",
        "INFO",
        "dfs.DataNode$PacketResponder",
        "PacketResponder 0 for block blk_4 Interrupted",
    ),
]


def write_log(path: Path, lines=LINES) -> Path:
    path.write_text(
        "".join(
            f"{day} {time} 148 {level} {component}: {message}\n"
            for day, time, level, component, message in lines
        ),
        encoding="utf-8",
    )
    return path


def records(lines=LINES) -> list[pairs.Record]:
    text = [f"{d} {t} 148 {lv} {c}: {m}" for d, t, lv, c, m in lines]
    return pairs.to_records(
        parse_line(line, number) for number, line in enumerate(text, start=1)
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def a_pair(
    question="How many lines came from dfs.FSDataset?",
    answer_type="count",
    expected=2,
    query=None,
    status="ok",
):
    target = {
        "status": status,
        "answer_type": answer_type if status == "ok" else None,
        "query_json": json.dumps(
            query or {"query": {"term": {"component": "dfs.FSDataset"}}, "size": 0}
        )
        if status == "ok"
        else "{}",
        "explanation": "Counts lines.",
    }
    return {
        "id": "x",
        "question": question,
        "answer_type": answer_type if status == "ok" else None,
        "expected": expected,
        "messages": [{}, {}, {"role": "assistant", "content": json.dumps(target)}],
    }


def committed() -> list[dict]:
    rows = []
    for name in ("train.jsonl", "validation.jsonl"):
        with (PAIRS_DIR / name).open(encoding="utf-8") as file:
            rows += [dict(json.loads(line), file=name) for line in file]
    return rows


class FakeRunner:
    """Answers each guarded query from a table built with the direct scan."""

    def __init__(self, table=None, fail_index=False):
        self.table, self.fail_index = table or {}, fail_index
        self.file_id = None
        self.cleaned = False

    def index(self, file_id, lines):
        if self.fail_index:
            raise ConnectionError("refused")
        self.file_id = file_id

    def search(self, body):
        inner = body["query"]["bool"].get("must", [None])[0]
        key = json.dumps([inner, body.get("aggs"), body.get("sort")], sort_keys=True)
        empty = {
            "hits": {"total": {"value": -1}, "hits": []},
            "aggregations": defaultdict(lambda: {"buckets": []}),
        }
        return self.table.get(key, empty)

    def cleanup(self, file_id):
        self.cleaned = True


def response_for(pair: dict) -> tuple[str, dict]:
    """The response OpenSearch would give for a pair whose answer is right."""
    query = json.loads(pairs.target_of(pair)["query_json"])
    body = guard_query(query, "any-file")
    inner = body["query"]["bool"].get("must", [None])[0]
    key = json.dumps([inner, body.get("aggs"), body.get("sort")], sort_keys=True)
    expected = pair["expected"]
    if pair["answer_type"] == "count":
        return key, {"hits": {"total": {"value": expected}, "hits": []}}
    if pair["answer_type"] == "lines":
        hits = [{"_source": {"line_no": n}} for n in expected]
        return key, {"hits": {"total": {"value": len(hits)}, "hits": hits}}
    ((name, spec),) = query["aggs"].items()
    if "date_histogram" in spec:
        buckets = [
            {"key_as_string": k + ".000Z", "doc_count": c} for k, c in expected.items()
        ]
    else:
        buckets = [{"key": k, "doc_count": c} for k, c in expected]
    return key, {
        "hits": {"total": {"value": 0}, "hits": []},
        "aggregations": {name: {"buckets": buckets}},
    }


def honest_runner(sample: Path) -> FakeRunner:
    built = pairs.build_pairs(pairs.to_records(pairs.parse_sample(sample)))
    return FakeRunner(dict(response_for(p) for p in built if p["answer_type"]))


# 1 ---------------------------------------------------------------------------


def test_US_10_T_1_messages_use_the_apps_prompt_and_a_generated_query_target():
    recs = records()
    context = pairs.file_context(recs)
    built = pairs.build_pairs(recs)
    assert built
    for pair in built:
        system, user, assistant = pair["messages"]
        assert system == {"role": "system", "content": SYSTEM_PROMPT}
        assert user == {
            "role": "user",
            "content": user_message(pair["question"], context),
        }
        target = GeneratedQuery.model_validate_json(assistant["content"])
        assert target.answer_type == pair["answer_type"]


def test_US_10_T_1_context_matches_what_the_app_reads_from_opensearch():
    context = pairs.file_context(records())
    assert context.lines_total == 10
    assert context.first_timestamp == datetime(2008, 11, 9, 20, 36, 15)
    assert context.last_timestamp == datetime(2008, 11, 10, 2, 5)
    assert list(context.level_counts.items()) == [("INFO", 7), ("WARN", 3)]


# 2 ---------------------------------------------------------------------------


def test_US_10_T_1_every_ok_query_passes_the_guard():
    for pair in pairs.build_pairs(records()):
        target = pairs.target_of(pair)
        if target["status"] == "ok":
            body = guard_query(json.loads(target["query_json"]), "file-1")
            assert body["query"]["bool"]["filter"] == [{"term": {"file_id": "file-1"}}]


# 3 ---------------------------------------------------------------------------


def test_US_10_T_1_answers_come_from_a_direct_scan():
    recs = records()
    assert pairs.scan_count(recs, pairs.Filter(level="WARN")) == 3
    assert (
        pairs.scan_count(
            recs, pairs.Filter(component="dfs.DataNode$DataXceiver", level="WARN")
        )
        == 2
    )
    assert pairs.scan_count(recs, pairs.Filter(phrase="Served block")) == 2
    assert pairs.scan_lines(recs, pairs.Filter(block="blk_3")) == [5, 6, 8]
    window = pairs.Filter(
        start=datetime(2008, 11, 9, 21, 0), end=datetime(2008, 11, 9, 21, 5)
    )
    assert pairs.scan_count(recs, window) == 2  # both ends included
    assert pairs.scan_terms(recs, pairs.Filter(), "component", 2) == [
        ["dfs.DataNode$DataXceiver", 4],
        ["dfs.DataNode$PacketResponder", 3],
    ]
    assert pairs.scan_terms(recs, pairs.Filter(level="INFO"), "block_ids", 1) == [
        ["blk_1", 3]
    ]
    assert pairs.scan_histogram(recs, pairs.Filter(level="WARN"), "hour") == {
        "2008-11-09T20:00:00": 1,
        "2008-11-09T21:00:00": 1,
        "2008-11-10T02:00:00": 1,
    }
    assert pairs.scan_histogram(recs, pairs.Filter(), "day") == {
        "2008-11-09T00:00:00": 6,
        "2008-11-10T00:00:00": 4,
    }


def test_US_10_T_1_phrases_match_whole_adjacent_words():
    assert pairs.has_phrase("Served block blk_1 to /10.0.0.1", "served block")
    assert not pairs.has_phrase("block Served blk_1", "Served block")
    assert not pairs.has_phrase("Unserved block", "Served block")


# 4 ---------------------------------------------------------------------------


def test_US_10_T_1_pair_is_kept_only_when_the_query_returns_the_expected_answer():
    pair = a_pair(expected=2)
    right = lambda body: {"hits": {"total": {"value": 2}, "hits": []}}  # noqa: E731
    wrong = lambda body: {"hits": {"total": {"value": 3}, "hits": []}}  # noqa: E731
    assert pairs.verify(pair, "file-1", right) is None
    assert pairs.verify(pair, "file-1", wrong) == "result 3 != expected 2"


def test_US_10_T_1_pair_the_guard_rejects_is_dropped_with_the_reason():
    pair = a_pair(query={"query": {"match_all": {}}, "script": {"source": "1"}})
    reason = pairs.verify(pair, "file-1", lambda body: pytest.fail("must not run"))
    assert reason.startswith("guard: ")


def test_US_10_T_1_dropped_pairs_are_listed_in_the_report(tmp_path, monkeypatch):
    sample = write_log(tmp_path / "sample.log")
    runner = honest_runner(sample)
    eval_questions = pairs.load_eval_questions()
    built = pairs.build_pairs(pairs.to_records(pairs.parse_sample(sample)))
    checked = next(
        pair
        for pair in built
        if pair["answer_type"] == "count"
        and pairs.exclusion(pair, eval_questions) is None
    )
    victim, _ = response_for(checked)
    runner.table[victim] = {"hits": {"total": {"value": 999}, "hits": []}}
    monkeypatch.setattr(pairs, "MIN_PAIRS", 1)
    out = tmp_path / "out"
    assert (
        pairs.main(
            ["--sample", str(sample), "--out", str(out)],
            runner=runner,
            expected_sha256=sha256(sample),
        )
        == 0
    )
    report = json.loads((out / "report.json").read_text())
    assert report["dropped"] >= 1
    assert all(
        item["reason"].startswith("result 999") for item in report["dropped_pairs"]
    )
    kept_ids = {
        json.loads(line)["id"]
        for name in ("train.jsonl", "validation.jsonl")
        for line in (out / name).read_text().splitlines()
    }
    assert not kept_ids & {item["id"] for item in report["dropped_pairs"]}
    assert runner.cleaned


# 5 ---------------------------------------------------------------------------

EVAL = [
    {
        "id": "q031",
        "question": "How many WARN lines are in this file?",
        "answer_type": "count",
        "expected": 3371,
    },
    {
        "id": "q009",
        "question": "How many lines mention block blk_5049660172471227418?",
        "answer_type": "count",
        "expected": 222,
    },
    {
        "id": "q012",
        "question": "Which log levels appear in this file?",
        "answer_type": "list",
        "expected": ["INFO", "WARN"],
    },
]


def test_US_10_T_1_same_words_as_an_evaluation_question_is_excluded():
    pair = a_pair(question="How many WARN lines are there?", expected=1)
    assert pairs.exclusion(pair, EVAL) == {"rule": "same words", "matched": "q031"}


def test_US_10_T_1_same_answer_as_an_evaluation_question_is_excluded():
    assert pairs.exclusion(
        a_pair(question="Count the alerts from dfs.FSDataset.", expected=3371), EVAL
    ) == {
        "rule": "same answer",
        "matched": "q031",
    }
    levels = a_pair(
        question="Break dfs.FSDataset down by severity.",
        answer_type="aggregation",
        expected=[["INFO", 5], ["WARN", 1]],
        query={
            "size": 0,
            "aggs": {"top_level": {"terms": {"field": "level", "size": 10}}},
        },
    )
    assert pairs.exclusion(levels, EVAL) == {"rule": "same answer", "matched": "q012"}


def test_US_10_T_1_same_block_as_an_evaluation_question_is_excluded():
    pair = a_pair(
        question="Show every entry for blk_5049660172471227418.",
        answer_type="lines",
        expected=[1, 2],
    )
    assert pairs.exclusion(pair, EVAL) == {"rule": "same block", "matched": "q009"}


def test_US_10_T_1_same_words_or_query_as_a_prompt_example_is_excluded():
    question, answer = EXAMPLES[0]
    assert (
        pairs.exclusion(a_pair(question=question, expected=7), [])["rule"]
        == "same words"
    )
    copied = a_pair(
        question="Tally the rows where something went wrong.",
        expected=7,
        query=answer["query"],
    )
    assert pairs.exclusion(copied, []) == {
        "rule": "same query",
        "matched": f"prompt example: {question}",
    }


def test_US_10_T_1_unrelated_pair_is_not_excluded():
    assert (
        pairs.exclusion(
            a_pair(
                question="How many lines came from dfs.DataNode$DataTransfer?",
                expected=86,
            ),
            EVAL,
        )
        is None
    )


def test_US_10_T_1_committed_pairs_repeat_no_evaluation_question_or_prompt_example():
    eval_questions = pairs.load_eval_questions()
    assert len(eval_questions) == 65
    for pair in committed():
        assert pairs.exclusion(pair, eval_questions) is None, pair["id"]


# 6 ---------------------------------------------------------------------------


def test_US_10_T_1_last_phrasing_of_each_template_is_held_out_for_validation():
    built = pairs.build_pairs(records())
    phrasings = {t.name: len(t.phrasings) for t in pairs.TEMPLATES}
    for pair in built:
        last = pair["phrasing"] == phrasings[pair["template"]] - 1
        assert pair["split"] == ("validation" if last else "train")
    train = {p["question"] for p in built if p["split"] == "train"}
    validation = {p["question"] for p in built if p["split"] == "validation"}
    assert train and validation and not train & validation


def test_US_10_T_1_committed_splits_are_disjoint_and_non_empty():
    rows = committed()
    train = {r["question"] for r in rows if r["file"] == "train.jsonl"}
    validation = {r["question"] for r in rows if r["file"] == "validation.jsonl"}
    assert train and validation and not train & validation
    last = {t.name: len(t.phrasings) - 1 for t in pairs.TEMPLATES}
    assert all(
        (r["phrasing"] == last[r["template"]]) == (r["file"] == "validation.jsonl")
        for r in rows
    )


# 7 ---------------------------------------------------------------------------


def test_US_10_T_1_unsupported_pairs_have_the_unsupported_target():
    unsupported = [p for p in pairs.build_pairs(records()) if p["answer_type"] is None]
    assert len(unsupported) >= 10
    for pair in unsupported:
        target = pairs.target_of(pair)
        assert {k: target[k] for k in ("status", "answer_type", "query_json")} == {
            "status": "unsupported",
            "answer_type": None,
            "query_json": "{}",
        }
        assert target["explanation"]
        assert pair["expected"] is None
        assert (
            pairs.verify(pair, "file-1", lambda body: pytest.fail("must not run"))
            is None
        )


def test_US_10_T_1_committed_files_hold_at_least_10_unsupported_pairs():
    assert sum(1 for r in committed() if r["answer_type"] is None) >= 10


# 8 ---------------------------------------------------------------------------


def test_US_10_T_1_same_sample_gives_byte_identical_pair_files(tmp_path, monkeypatch):
    sample = write_log(tmp_path / "sample.log")
    monkeypatch.setattr(pairs, "MIN_PAIRS", 1)
    outputs = []
    for run in ("a", "b"):
        out = tmp_path / run
        code = pairs.main(
            ["--sample", str(sample), "--out", str(out)],
            runner=honest_runner(sample),
            expected_sha256=sha256(sample),
        )
        assert code == 0
        outputs.append(
            [(out / name).read_bytes() for name in ("train.jsonl", "validation.jsonl")]
        )
    assert outputs[0] == outputs[1]
    assert pairs.build_pairs(records()) == pairs.build_pairs(records())


# 9 ---------------------------------------------------------------------------


def test_US_10_T_1_wrong_sample_hash_exits_1_and_writes_nothing(tmp_path, capsys):
    sample = write_log(tmp_path / "sample.log")
    out = tmp_path / "out"
    runner = FakeRunner()
    assert (
        pairs.main(
            ["--sample", str(sample), "--out", str(out)],
            runner=runner,
            expected_sha256="0" * 64,
        )
        == 1
    )
    assert "SHA-256 mismatch" in capsys.readouterr().out
    assert not out.exists() and runner.file_id is None


def test_US_10_T_1_unreachable_opensearch_exits_1_and_writes_nothing(tmp_path, capsys):
    sample = write_log(tmp_path / "sample.log")
    out = tmp_path / "out"
    code = pairs.main(
        ["--sample", str(sample), "--out", str(out)],
        runner=FakeRunner(fail_index=True),
        expected_sha256=sha256(sample),
    )
    assert code == 1
    assert (
        capsys.readouterr().out.strip()
        == "OpenSearch can't be reached: ConnectionError."
    )
    assert not out.exists()


def test_US_10_T_1_fewer_than_100_verified_pairs_exits_1_and_writes_nothing(
    tmp_path, capsys
):
    sample = write_log(tmp_path / "sample.log")
    out = tmp_path / "out"
    runner = FakeRunner()  # every query gets a wrong answer
    assert (
        pairs.main(
            ["--sample", str(sample), "--out", str(out)],
            runner=runner,
            expected_sha256=sha256(sample),
        )
        == 1
    )
    message = capsys.readouterr().out.strip()
    assert message.startswith("Only ") and message.endswith("at least 100 are needed.")
    assert not out.exists() and runner.cleaned


# 10 --------------------------------------------------------------------------


def test_US_10_T_1_committed_pair_files_hold_at_least_100_verified_pairs():
    rows = committed()
    assert len(rows) >= 100
    assert len({r["id"] for r in rows}) == len(rows)
    report = json.loads((PAIRS_DIR / "report.json").read_text(encoding="utf-8"))
    assert report["sample_sha256"] == pairs.EXPECTED_SAMPLE_SHA256
    assert report["kept"] == len(rows) == report["train"] + report["validation"]
    assert report["built"] == report["excluded"] + report["dropped"] + report["kept"]
    assert report["excluded"] == len(report["excluded_pairs"])
    assert report["dropped"] == len(report["dropped_pairs"])
    assert sum(v["kept"] for v in report["by_answer_type"].values()) == report["kept"]
