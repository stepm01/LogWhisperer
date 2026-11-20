"""Tests for eval/scoring.py: reading values out of plain-English answers."""

import pytest

from eval.scoring import (
    extract_count,
    extract_items,
    extract_time,
    extract_yes_no,
    is_correct,
)
from eval.verify import load_questions

# One realistic right answer per evaluation question, phrased the way an LLM
# might, with line citations, times and IDs mixed in.
RIGHT = {
    "q001": "The file has 100,001 log lines (lines 1–100001).",
    "q002": "There are 96,630 INFO lines, for example lines 1, 2 and 3.",
    "q003": "There are no ERROR lines in this file.",
    "q004": '15,405 lines contain the phrase "Receiving block" (e.g. line 7).',
    "q005": 'I found 15326 lines with "Received block", such as lines 12 and 15.',
    "q006": "1,061 block verification successes were logged (lines 40, 88, 91).",
    "q007": "dfs.FSDataset emitted 58 WARN lines, e.g. line 5531.",
    "q008": "dfs.PendingReplicationBlocks$PendingReplicationMonitor emitted two lines (lines 90210 and 90211).",
    "q009": "Block blk_5049660172471227418 is mentioned on 222 lines, starting at line 3012.",
    "q010": "Between 2008-11-09 21:00:00 and 21:10:00 UTC there were 776 lines.",
    "q011": "577 WARN lines occurred from 2008-11-09 22:00:00 through 23:00:00 UTC.",
    "q012": "Two levels appear: INFO and WARN.",
    "q015": "dfs.FSNamesystem emitted the most lines.",
    "q017": "Blocks blk_47143009133205275 and blk_7942900066050332481 timed out (lines 90210, 90211).",
    "q018": "PIDs 26, 27, 28, 31, 33, 34 and 35 emitted WARN lines from dfs.FSNamesystem (see lines 12 and 4410).",
    "q020": "The first log line is at 2008-11-09 20:35:33 (line 1).",
    "q021": "The last line was logged at 2008-11-11T11:13:45, line 100001.",
    "q022": "The first WARN line occurred at 21:38:37 on 2008-11-09 (line 5531).",
    "q023": "The last WARN line is from 081111 101418.",
    "q024": "blk_5049660172471227418 was first mentioned at 2008-11-10 02:07:40 UTC (line 3012).",
    "q025": "PendingReplicationMonitor first timed out a block at 2008-11-11 07:14:34.",
    "q026": "No, there are no ERROR lines.",
    "q027": "There were no WARN lines between 21:00:00 and 21:10:00 on 2008-11-09.",
    "q028": "No. dfs.DataBlockScanner didn't emit any WARN lines.",
    "q029": "Block blk_5049660172471227418 does not appear in any WARN line.",
    "q030": "Yes, blk_-5139134926908153039 appears in 3 WARN lines (lines 220, 221 and 5000).",
}

WRONG = {
    "q001": "The file has 100,000 log lines.",
    "q003": "There are 4 ERROR lines (lines 10, 11, 12, 13).",
    "q008": "dfs.PendingReplicationBlocks$PendingReplicationMonitor emitted three lines.",
    "q010": "Between 21:00 and 21:10 there were 775 lines.",
    "q012": "INFO, WARN and ERROR appear.",
    "q017": "Only blk_47143009133205275 timed out.",
    "q018": "PIDs 26, 27 and 28 emitted WARN lines from dfs.FSNamesystem.",
    "q020": "The first log line is at 2008-11-09 20:35:34.",
    "q026": "Yes, there are 2 ERROR lines.",
    "q030": "No, it never appears in a WARN line.",
}


@pytest.fixture(scope="module")
def questions() -> dict:
    return {q["id"]: q for q in load_questions()}


@pytest.mark.parametrize("question_id", sorted(RIGHT))
def test_right_answers_are_marked_right(questions: dict, question_id: str) -> None:
    question = questions[question_id]
    correct, read_as = is_correct(
        question["answer_type"], question["expected"], RIGHT[question_id]
    )
    assert correct, f"read {read_as!r}"


@pytest.mark.parametrize("question_id", sorted(WRONG))
def test_wrong_answers_are_marked_wrong(questions: dict, question_id: str) -> None:
    question = questions[question_id]
    correct, _ = is_correct(
        question["answer_type"], question["expected"], WRONG[question_id]
    )
    assert not correct


def test_every_list_question_with_long_answers(questions: dict) -> None:
    """q013, q014, q016 and q019 have long expected lists: echo them in a sentence."""
    for question_id in ("q013", "q014", "q016", "q019"):
        question = questions[question_id]
        answer = "These ones: " + ", ".join(question["expected"]) + " (lines 4, 9)."
        assert is_correct("list", question["expected"], answer)[0], question_id
        missing_one = "These ones: " + ", ".join(question["expected"][1:]) + "."
        if len(question["expected"]) > 1:
            assert not is_correct("list", question["expected"], missing_one)[0], (
                question_id
            )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The count is 776.", 776),
        ("Total: 1,234,567 lines", 1234567),
        ("There are none.", 0),
        ("zero matching lines", 0),
        ("Lines 4 and 9 show 2 failures", 2),
        ("At 21:10:00 on 2008-11-09, block blk_123 failed twice", None),
        ("I couldn't find an answer", None),
    ],
)
def test_extract_count(text: str, expected: int | None) -> None:
    assert extract_count(text) == expected


def test_versions_and_decimals_are_not_counts() -> None:
    assert extract_count("Using v2 at 0.5 seconds, 7 lines matched") == 7


def test_component_names_with_e_g_are_not_components() -> None:
    assert extract_items(
        "e.g. dfs.DataNode and i.e. dfs.FSNamesystem", ["dfs.DataNode"]
    ) == {
        "dfs.DataNode",
        "dfs.FSNamesystem",
    }


def test_warning_counts_as_warn() -> None:
    assert extract_items("INFO and WARNING", ["INFO", "WARN"]) == {"INFO", "WARN"}


def test_mixed_item_kinds_are_unreadable() -> None:
    assert extract_items("anything", ["INFO", "blk_1"]) is None


def test_expected_empty_list_rejects_any_item() -> None:
    assert is_correct("list", [], "None of them.")[0]
    assert not is_correct("list", [], "Only blk_1.")[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("at 2008-11-09T20:35:33", "2008-11-09T20:35:33"),
        ("at 2008-11-09 20:35:33 UTC", "2008-11-09T20:35:33"),
        ("raw: 081109 203533 143 INFO", "2008-11-09T20:35:33"),
        ("20:35:33 on 2008-11-09", "2008-11-09T20:35:33"),
        ("sometime on 2008-11-09", None),
        ("at 20:35:33", None),
    ],
)
def test_extract_time(text: str, expected: str | None) -> None:
    assert extract_time(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Yes.", True),
        ("no", False),
        ("There are 3 such lines.", True),
        ("There are 0 such lines.", False),
        ("It isn't mentioned.", False),
        ("Hard to say.", None),
    ],
)
def test_extract_yes_no(text: str, expected: bool | None) -> None:
    assert extract_yes_no(text) is expected


def test_unknown_answer_type() -> None:
    with pytest.raises(ValueError, match="answer_type"):
        is_correct("essay", "x", "y")


# Review of #91: an unrelated count must not turn a "no" into a "yes".
@pytest.mark.parametrize(
    ("question_id", "answer", "read_as", "correct"),
    [
        # A right "no" that also mentions a positive count of something else.
        (
            "q027",
            "There are no WARN lines in this range; 776 INFO lines were logged.",
            False,
            True,
        ),
        # A wrong "no" (the block is in WARN lines) must not pass as a "yes".
        (
            "q030",
            "The block is mentioned in 3 INFO lines but not in any WARN line.",
            False,
            False,
        ),
        # A right "yes" next to a negation about something else.
        (
            "q030",
            "blk_-5139134926908153039 appears in 3 WARN lines; no ERROR line mentions it.",
            True,
            True,
        ),
        # Clauses about the asked-for level that disagree: unreadable, so wrong.
        (
            "q027",
            "There were no WARN lines in that range, but 3 WARN lines came right after.",
            None,
            False,
        ),
    ],
)
def test_yes_no_reads_the_clause_about_the_question(
    questions: dict, question_id: str, answer: str, read_as: bool | None, correct: bool
) -> None:
    q = questions[question_id]
    assert is_correct(q["answer_type"], q["expected"], answer, q["question"]) == (
        correct,
        read_as,
    )


# Second review of #91: a negation about something else, joined with "and", must
# not decide the answer either way.
@pytest.mark.parametrize(
    ("question_id", "answer", "read_as", "correct"),
    [
        # A wrong answer to q027 (expects no WARN lines) must not get credit.
        (
            "q027",
            "There are 3 WARN lines and no ERROR lines in that range.",
            True,
            False,
        ),
        # A right "yes" to q030 must not be rejected by "no ERROR lines".
        (
            "q030",
            "blk_-5139134926908153039 appears in 3 WARN lines and no ERROR lines.",
            True,
            True,
        ),
        # The reverse order: the asked-for level is negated, the other is counted.
        (
            "q029",
            "blk_5049660172471227418 appears in 2 INFO lines and no WARN lines.",
            False,
            True,
        ),
        (
            "q028",
            "dfs.DataBlockScanner emitted 1,200 INFO lines and no WARN lines.",
            False,
            True,
        ),
        (
            "q026",
            "There are 776 INFO lines and no ERROR lines.",
            False,
            True,
        ),
        # "and" inside a time range doesn't split the clause.
        (
            "q027",
            "There were no WARN lines between 21:00:00 and 21:10:00 on 2008-11-09.",
            False,
            True,
        ),
        # Two clauses about the asked-for level that disagree stay unreadable.
        (
            "q027",
            "There were no WARN lines in that range and 3 WARN lines right after.",
            None,
            False,
        ),
        # Among clauses naming the level, the one naming the asked-for block wins.
        (
            "q029",
            (
                "No WARN line mentions blk_5049660172471227418 and 12 WARN lines"
                " mention other blocks."
            ),
            False,
            True,
        ),
    ],
)
def test_yes_no_ignores_a_joined_clause_about_something_else(
    questions: dict, question_id: str, answer: str, read_as: bool | None, correct: bool
) -> None:
    q = questions[question_id]
    assert is_correct(q["answer_type"], q["expected"], answer, q["question"]) == (
        correct,
        read_as,
    )


def test_yes_no_with_mixed_clauses_and_no_question_is_unreadable() -> None:
    assert (
        extract_yes_no("There are no WARN lines; 776 INFO lines were logged.") is None
    )


def test_numbers_with_commas_and_component_dots_stay_in_one_clause() -> None:
    assert extract_yes_no("dfs.FSDataset logged 1,061 such lines.") is True


# Review of #91: a timestamp that isn't a real time is unreadable, not a crash.
@pytest.mark.parametrize(
    "text", ["The last WARN is 081111 250000.", "At 081341 101418."]
)
def test_impossible_hdfs_time_is_unreadable(text: str) -> None:
    assert extract_time(text) is None
    assert is_correct("time", "2008-11-11T10:14:18", text) == (False, None)


def test_US_4_T_8_multi_number_citations_are_not_list_items() -> None:
    """The q018 answer from the first live run was right; its citations aren't PIDs."""
    answer = (
        "Seven WARN lines from dfs.FSNamesystem matched, one each from PIDs 26, 27, "
        "28, 31, 33, 34, and 35 (lines 7492, 8790, 13081, 33936, 56040, 61412, 94735)."
    )
    expected = ["26", "27", "28", "31", "33", "34", "35"]
    assert extract_items(answer, expected) == set(expected)
    assert is_correct("list", expected, answer)[0]


@pytest.mark.parametrize(
    "citation",
    ["lines 7492, 8790, 13081 and 33936", "lines 1,061 and 2,000", "lines 12-40"],
)
def test_US_4_T_8_whole_citations_are_removed_before_reading_numbers(citation) -> None:
    assert extract_items(f"PIDs 26 and 27 ({citation}).", ["26", "27"]) == {"26", "27"}
    assert extract_count(f"There are 5 matching lines ({citation}).") == 5
