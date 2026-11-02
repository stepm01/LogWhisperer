"""Structural and independent-answer checks for questions_v1.jsonl."""

from pathlib import Path

import pytest

from eval.verify import (
    DEFAULT_QUESTIONS,
    DEFAULT_SAMPLE,
    EXPECTED_SAMPLE_SHA256,
    VERIFIERS,
    load_questions,
    load_records,
    sample_sha256,
    verify,
)

EXPECTED_KEYS = {"id", "question", "expected", "answer_type", "how_verified"}
ANSWER_TYPES = {
    "count": int,
    "list": list,
    "time": str,
    "yes_no": bool,
}
PROMPT_EXAMPLES = {
    "How many lines mention an exception?",
    "Show the warnings from the DataXceiver between 21:00 and 21:05",
    "Which 3 components log the most lines?",
    "How many warnings were logged each hour?",
    "What was the CPU usage on each DataNode?",
}


@pytest.fixture(scope="module")
def questions() -> list[dict]:
    return load_questions(DEFAULT_QUESTIONS)


def test_has_exactly_30_ordered_unique_questions(questions: list[dict]) -> None:
    ids = [question["id"] for question in questions]

    assert ids == [f"q{number:03d}" for number in range(1, 31)]
    assert len({question["question"] for question in questions}) == 30


def test_every_question_has_the_contract_fields_and_expected_type(
    questions: list[dict],
) -> None:
    for question in questions:
        assert set(question) == EXPECTED_KEYS
        expected_type = ANSWER_TYPES[question["answer_type"]]
        assert type(question["expected"]) is expected_type
        assert question["question"].strip()


def test_every_question_records_its_verification_command(
    questions: list[dict],
) -> None:
    for question in questions:
        assert question["how_verified"].startswith(
            f"python -m eval.verify --id {question['id']}; direct scan:"
        )


def test_every_question_has_an_independent_verifier(questions: list[dict]) -> None:
    assert set(VERIFIERS) == {question["id"] for question in questions}


def test_query_agent_prompt_examples_are_not_in_the_evaluation_set(
    questions: list[dict],
) -> None:
    assert PROMPT_EXAMPLES.isdisjoint({question["question"] for question in questions})


@pytest.mark.skipif(not DEFAULT_SAMPLE.exists(), reason="demo sample is git-ignored")
def test_all_expected_answers_match_the_fixed_demo_sample(
    questions: list[dict],
) -> None:
    assert sample_sha256(DEFAULT_SAMPLE) == EXPECTED_SAMPLE_SHA256
    assert verify(questions, load_records(DEFAULT_SAMPLE), None) == []


def test_questions_file_has_one_json_object_per_physical_line() -> None:
    physical_lines = Path(DEFAULT_QUESTIONS).read_text(encoding="utf-8").splitlines()

    assert len(physical_lines) == 30
    assert all(line.startswith("{") and line.endswith("}") for line in physical_lines)
