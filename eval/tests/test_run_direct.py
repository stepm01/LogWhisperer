"""US-4-T-5: eval.run --direct answers in-process with the backend's functions.

Fakes stand in for the language model, OpenSearch and the indexer, so these
tests need no API key, network or running service.
"""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from eval import run
from eval.verify import REPO_ROOT

run._use_backend()
from app.ask import LLMUnavailableError  # noqa: E402  (needs backend/ on the path)

DIRECT_ASKER = run.direct_asker  # kept before a test replaces it in main()
LLM_CLIENT = object()  # never called: the fakes below replace the model calls
CONTEXT = {"lines_total": 100_001}


@dataclass
class FakeQuery:
    question: str


@dataclass
class FakeAnswer:
    status: str
    answer: str
    model: str = "claude-haiku-5-5"
    input_tokens: int = 1_000
    output_tokens: int = 200


class FakeBackend:
    """Records every call and answers from a fixed table."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.calls: list[tuple] = []

    def read_context(self, file_id: str) -> dict:
        self.calls.append(("context", file_id))
        return CONTEXT

    def write_query(self, question: str, file_id: str, context: Any, client: Any):
        self.calls.append(("query", question, file_id, context, client))
        return FakeQuery(question)

    def answer(self, question: str, file_id: str, query: Any, client: Any):
        self.calls.append(("answer", question, file_id, query, client))
        result = self.answers[question]
        if isinstance(result, Exception):
            raise result
        return result

    def asker(self, file_id: str = "file-a") -> run.Asker:
        return DIRECT_ASKER(
            file_id,
            LLM_CLIENT,
            context_reader=self.read_context,
            query_writer=self.write_query,
            answerer=self.answer,
        )


QUESTIONS = [
    {"id": "q1", "question": "How many ERROR lines?", "expected": 0,
     "answer_type": "count"},
    {"id": "q2", "question": "Any WARN lines?", "expected": True,
     "answer_type": "yes_no"},
]  # fmt: skip


def write_questions(path: Path) -> Path:
    path.write_text("".join(json.dumps(q) + "\n" for q in QUESTIONS))
    return path


# 1. Each question goes through generate_query, then generate_answer.
def test_US_4_T_5_direct_asker_passes_question_through_query_and_answer() -> None:
    backend = FakeBackend({"How many ERROR lines?": FakeAnswer("answered", "0.")})

    response = backend.asker("file-a")("How many ERROR lines?")

    assert backend.calls == [
        ("context", "file-a"),
        ("query", "How many ERROR lines?", "file-a", CONTEXT, LLM_CLIENT),
        (
            "answer",
            "How many ERROR lines?",
            "file-a",
            FakeQuery("How many ERROR lines?"),
            LLM_CLIENT,
        ),
    ]
    assert response == {
        "status": "answered",
        "answer": "0.",
        "model": "claude-haiku-5-5",
        "usage": {"input_tokens": 1_000, "output_tokens": 200},
    }


# 2. The file context is read once per run.
def test_US_4_T_5_direct_asker_reads_the_file_context_once() -> None:
    backend = FakeBackend(
        {q["question"]: FakeAnswer("answered", "Yes.") for q in QUESTIONS}
    )
    ask = backend.asker()

    for _ in range(3):
        for question in QUESTIONS:
            ask(question["question"])

    assert [call for call in backend.calls if call[0] == "context"] == [
        ("context", "file-a")
    ]
    assert sum(call[0] == "answer" for call in backend.calls) == 6


# 3. evaluate scores direct answers and knows their cost.
def test_US_4_T_5_evaluate_scores_direct_answers_with_a_known_cost() -> None:
    backend = FakeBackend(
        {
            "How many ERROR lines?": FakeAnswer(
                "answered", "There are 0 matching log lines."
            ),
            "Any WARN lines?": FakeAnswer("no_match", "I don't know."),
        }
    )

    outcomes = run.evaluate(QUESTIONS, backend.asker())
    summary = run.summarize(outcomes)

    assert [(o.id, o.status, o.correct) for o in outcomes] == [
        ("q1", "answered", True),
        ("q2", "no_match", False),
    ]
    # Each answer: 1,000 input and 200 output tokens at $0.10 / $0.50 per million.
    assert summary.total_cost_usd == pytest.approx(
        2 * (1_000 * 0.10 + 200 * 0.50) / 1e6
    )
    assert {o.model for o in outcomes} == {"claude-haiku-5-5"}


# 4. A language-model failure costs one question, not the run.
def test_US_4_T_5_llm_failure_is_one_error_and_the_run_continues() -> None:
    backend = FakeBackend(
        {
            "How many ERROR lines?": LLMUnavailableError(
                "The language model is unavailable."
            ),
            "Any WARN lines?": FakeAnswer("answered", "Yes, 3 WARN lines."),
        }
    )

    outcomes = run.evaluate(QUESTIONS, backend.asker())

    assert [(o.id, o.status, o.correct) for o in outcomes] == [
        ("q1", "error", False),
        ("q2", "answered", True),
    ]
    assert outcomes[0].answer == (
        "LLMUnavailableError: The language model is unavailable."
    )


# 5. index_sample parses like the upload endpoint and indexes under a new ID.
def test_US_4_T_5_index_sample_parses_numbers_and_indexes_lines(
    tmp_path: Path,
) -> None:
    sample = tmp_path / "sample.log"
    sample.write_bytes(
        b"081109 203518 143 INFO dfs.DataNode$DataXceiver: Receiving block "
        b"blk_-1608999687919862906 src: /10.250.19.102:54106 "
        b"dest: /10.250.19.102:50010\n"
        b"not an HDFS line \xff\n"
        b"081109 203519 145 WARN dfs.FSNamesystem: last line"
    )
    calls: list[tuple[str, list]] = []

    file_id = run.index_sample(sample, lambda fid, lines: calls.append((fid, lines)))

    [(indexed_id, lines)] = calls
    assert indexed_id == file_id
    assert len(file_id) == 32 and int(file_id, 16) >= 0
    assert [line.line_no for line in lines] == [1, 2, 3]
    assert lines[0].parsed and lines[0].block_ids == ["blk_-1608999687919862906"]
    assert lines[0].event_id == "E5"
    assert not lines[1].parsed and "�" in lines[1].raw
    assert lines[2].level == "WARN"
    # A new ID every time, as with POST /api/logs/upload.
    assert run.index_sample(sample, lambda *_: 0) != file_id


@pytest.fixture
def no_side_effects(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict:
    """Run main() without indexing, uploading, a real model or writing data/."""
    seen: dict[str, Any] = {"indexed": [], "uploaded": [], "asked_about": []}
    backend = FakeBackend(
        {q["question"]: FakeAnswer("answered", "Yes.") for q in QUESTIONS}
    )

    def fake_direct_asker(file_id: str, llm_client: Any) -> run.Asker:
        seen["asked_about"].append(file_id)
        return backend.asker(file_id)

    monkeypatch.setattr(run, "index_sample", lambda s: seen["indexed"].append(s))
    monkeypatch.setattr(run, "upload_sample", lambda *a: seen["uploaded"].append(a))
    monkeypatch.setattr(run, "direct_asker", fake_direct_asker)
    monkeypatch.setattr(run, "default_llm_client", lambda: LLM_CLIENT)
    monkeypatch.setattr(run, "REPORTS_DIR", tmp_path / "reports")
    seen["questions"] = write_questions(tmp_path / "questions.jsonl")
    return seen


# 6. No API key: stop with exit code 1, before indexing.
def test_US_4_T_5_direct_without_api_key_exits_1_with_a_message() -> None:
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}

    done = subprocess.run(
        [sys.executable, "-m", "eval.run", "--direct"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert done.returncode == 1
    assert done.stderr.strip() == run.NO_KEY
    assert run.NO_KEY == "--direct needs ANTHROPIC_API_KEY (see eval/README.md)."


def test_US_4_T_5_direct_without_api_key_indexes_nothing(
    monkeypatch: pytest.MonkeyPatch, no_side_effects: dict
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(SystemExit) as stopped:
        run.main(["--direct", "--questions", str(no_side_effects["questions"])])

    assert stopped.value.code == run.NO_KEY  # a message, so the exit status is 1
    assert no_side_effects["indexed"] == []
    assert no_side_effects["asked_about"] == []


# 7. Not the fixed demo sample: stop with exit code 1, before indexing.
def test_US_4_T_5_direct_with_another_sample_exits_before_indexing(
    monkeypatch: pytest.MonkeyPatch, no_side_effects: dict, tmp_path: Path
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
    other = tmp_path / "other.log"
    other.write_text("081109 203518 143 INFO dfs.DataNode: not the demo sample\n")

    with pytest.raises(SystemExit) as stopped:
        run.main(
            [
                "--direct",
                "--sample",
                str(other),
                "--questions",
                str(no_side_effects["questions"]),
            ]
        )

    assert (
        stopped.value.code
        == f"{other} isn't the fixed demo sample; see eval/README.md."
    )
    assert no_side_effects["indexed"] == []
    assert no_side_effects["asked_about"] == []


# 8. --file-id: ask about that file, index nothing.
def test_US_4_T_5_direct_with_file_id_asks_without_indexing(
    monkeypatch: pytest.MonkeyPatch, no_side_effects: dict
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")

    run.main(
        [
            "--direct",
            "--file-id",
            "abc123",
            "--questions",
            str(no_side_effects["questions"]),
        ]
    )

    assert no_side_effects["asked_about"] == ["abc123"]
    assert no_side_effects["indexed"] == []
    assert no_side_effects["uploaded"] == []
