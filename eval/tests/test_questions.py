"""Structural and independent-answer checks for questions_v1.jsonl and v2."""

from pathlib import Path

import pytest

from eval.verify import (
    DEFAULT_QUESTIONS,
    DEFAULT_SAMPLE,
    EXPECTED_SAMPLE_SHA256,
    QUESTIONS_V2,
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
    assert {question["id"] for question in questions} <= set(VERIFIERS)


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


# questions_v2.jsonl (Task 6.1, #102): v1 unchanged, then q031 onwards. Task 6.2
# (#103) appends q066-q100 to the same file, so these checks allow a longer set.


@pytest.fixture(scope="module")
def questions_v2() -> list[dict]:
    return load_questions(QUESTIONS_V2)


def test_v2_keeps_v1_byte_for_byte_and_numbers_the_rest_in_order() -> None:
    v1 = Path(DEFAULT_QUESTIONS).read_text(encoding="utf-8").splitlines()
    v2 = Path(QUESTIONS_V2).read_text(encoding="utf-8").splitlines()

    assert v2[:30] == v1
    assert len(v2) >= 65
    assert all(line.startswith("{") and line.endswith("}") for line in v2)


def test_v2_ids_are_consecutive_and_questions_unique(questions_v2: list[dict]) -> None:
    ids = [question["id"] for question in questions_v2]

    assert ids == [f"q{number:03d}" for number in range(1, len(ids) + 1)]
    assert len({question["question"] for question in questions_v2}) == len(ids)


def test_v2_new_questions_follow_the_contract(questions_v2: list[dict]) -> None:
    for question in questions_v2[30:]:
        assert set(question) == EXPECTED_KEYS
        assert type(question["expected"]) is ANSWER_TYPES[question["answer_type"]]
        assert question["question"].strip()
        assert question["how_verified"].startswith(
            "python -m eval.verify --questions eval/questions_v2.jsonl"
            f" --id {question['id']}; direct scan:"
        )


def test_v2_q031_to_q065_cover_every_answer_type(questions_v2: list[dict]) -> None:
    added = questions_v2[30:65]

    assert added[0]["id"] == "q031"
    assert added[-1]["id"] == "q065"
    assert {question["answer_type"] for question in added} == set(ANSWER_TYPES)


def test_v2_every_question_has_a_verifier_and_no_prompt_example(
    questions_v2: list[dict],
) -> None:
    texts = {question["question"] for question in questions_v2}

    assert {question["id"] for question in questions_v2} <= set(VERIFIERS)
    assert PROMPT_EXAMPLES.isdisjoint(texts)


@pytest.mark.skipif(not DEFAULT_SAMPLE.exists(), reason="demo sample is git-ignored")
def test_v2_expected_answers_match_the_fixed_demo_sample(
    questions_v2: list[dict],
) -> None:
    assert sample_sha256(DEFAULT_SAMPLE) == EXPECTED_SAMPLE_SHA256
    assert verify(questions_v2, load_records(DEFAULT_SAMPLE), None) == []
