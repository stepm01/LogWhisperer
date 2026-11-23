"""US-7-T-1: root-cause summaries with cited lines, one test or more per criterion.

The language model and OpenSearch are replaced by fakes: no API key, network or
search service is needed.
"""

from datetime import datetime
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.ask.query_agent import LLMUnavailableError
from app.ask.summary import (
    MAX_LINES,
    GeneratedSummary,
    SummarySentence,
    fetch_block_lines,
    summarize_block,
)
from app.models import LogLine

BLOCK = "blk_-1344575001117453716"
OTHER = "blk_42"


def line(no: int, message: str, block: str = BLOCK, level: str = "INFO") -> LogLine:
    return LogLine(
        file_id="file-a",
        line_no=no,
        timestamp=datetime(2008, 11, 10, 14, 0, no % 60),
        pid=143,
        level=level,
        component="dfs.DataNode$DataXceiver",
        message=message,
        raw=f"081110 1400{no % 60:02d} 143 {level} dfs.DataNode$DataXceiver: {message}",
        parsed=True,
        block_ids=[block],
        event_id="E5",
    )


LINES = [
    line(10, f"Receiving block {BLOCK} src: /10.0.0.1:50010"),
    line(11, f"Receiving block {BLOCK} src: /10.0.0.2:50010"),
    line(
        12, f"writeBlock {BLOCK} received exception java.io.IOException", level="WARN"
    ),
]


def say(
    *sentences: tuple[str, list[int]], status: str = "summarized"
) -> GeneratedSummary:
    return GeneratedSummary(
        status=status,
        sentences=[SummarySentence(text=t, line_nos=n) for t, n in sentences],
    )


class FakeLLM:
    """Stands in for anthropic.Anthropic; returns one canned answer or raises."""

    def __init__(self, parsed=None, stop_reason="end_turn", error=None) -> None:
        self.calls: list[dict] = []
        self.messages = SimpleNamespace(parse=self._parse)
        self._parsed, self._stop, self._error = parsed, stop_reason, error

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return SimpleNamespace(
            stop_reason=self._stop,
            parsed_output=self._parsed,
            usage=SimpleNamespace(input_tokens=900, output_tokens=120),
        )


def summarize(llm: FakeLLM, lines=LINES):
    return summarize_block(BLOCK, lines, llm)


# 1. a valid answer: summarized, at most 5 sentences, each citing given lines


def test_US_7_T_1_valid_answer_is_summarized_with_cited_sentences() -> None:
    llm = FakeLLM(
        say(
            ("Two DataNodes started receiving the block.", [10, 11]),
            ("The write then failed with an IOException.", [12]),
        )
    )

    result = summarize(llm)

    assert result.status == "summarized"
    assert [s.text for s in result.sentences] == [
        "Two DataNodes started receiving the block.",
        "The write then failed with an IOException.",
    ]
    assert all(s.line_nos and set(s.line_nos) <= {10, 11, 12} for s in result.sentences)
    assert (result.model, result.input_tokens, result.output_tokens) == (
        "claude-haiku-5-5",
        900,
        120,
    )


# 2. a sentence citing a line that wasn't sent is dropped


def test_US_7_T_1_drops_a_sentence_citing_a_line_not_sent() -> None:
    llm = FakeLLM(
        say(
            ("The write failed.", [12]),
            ("The NameNode never stored it.", [12, 99]),
            ("Something happened elsewhere.", [500]),
        )
    )

    result = summarize(llm)

    assert [s.text for s in result.sentences] == ["The write failed."]


# 3. a sentence with no citation, or with empty text, is dropped


@pytest.mark.parametrize(("text", "cited"), [("No evidence given.", []), ("   ", [12])])
def test_US_7_T_1_drops_uncited_or_empty_sentences(text: str, cited: list[int]) -> None:
    llm = FakeLLM(say(("The write failed.", [12]), (text, cited)))

    result = summarize(llm)

    assert [s.text for s in result.sentences] == ["The write failed."]


# 4. more than 5 valid sentences: the first 5 are kept


def test_US_7_T_1_keeps_only_the_first_five_sentences() -> None:
    llm = FakeLLM(say(*[(f"Claim {i}.", [10]) for i in range(1, 8)]))

    result = summarize(llm)

    assert [s.text for s in result.sentences] == [f"Claim {i}." for i in range(1, 6)]


# 5. nothing survives, or the model says so: insufficient evidence, no sentences


def test_US_7_T_1_nothing_valid_means_insufficient_evidence() -> None:
    llm = FakeLLM(say(("Made up.", [999]), ("Uncited.", [])))

    result = summarize(llm)

    assert (result.status, result.sentences) == ("insufficient_evidence", [])


def test_US_7_T_1_model_saying_insufficient_evidence_is_kept() -> None:
    llm = FakeLLM(say(("A guess anyway.", [10]), status="insufficient_evidence"))

    result = summarize(llm)

    assert (result.status, result.sentences) == ("insufficient_evidence", [])


# 6. only this block's lines go to the model, and the fetch asks for exactly them


def test_US_7_T_1_sends_every_given_line_and_nothing_else() -> None:
    llm = FakeLLM(say(("The write failed.", [12])))

    summarize(llm)

    call = llm.calls[0]
    content = call["messages"][0]["content"]
    for given in LINES:
        assert f"{given.line_no} |" in content
        assert given.message in content
    assert OTHER not in content
    assert call["output_format"] is GeneratedSummary
    assert "PacketResponder" in call["system"]  # the normal block life is described


class FakeSearch:
    def __init__(self, lines: list[LogLine]) -> None:
        self.lines, self.body = lines, None

    def search(self, index: str, body: dict) -> dict:
        self.index, self.body = index, body
        return {
            "hits": {
                "hits": [{"_source": x.model_dump(mode="json")} for x in self.lines]
            }
        }


def test_US_7_T_1_fetches_exactly_that_file_and_block_in_line_order() -> None:
    search = FakeSearch(LINES)

    lines = fetch_block_lines(search, "file-a", BLOCK)

    assert search.index == "logs"
    assert search.body["query"]["bool"]["filter"] == [
        {"term": {"file_id": "file-a"}},
        {"term": {"block_ids": BLOCK}},
    ]
    assert search.body["sort"] == [{"line_no": "asc"}]
    assert search.body["size"] == MAX_LINES == 200
    assert [x.line_no for x in lines] == [10, 11, 12]


# 7. no lines: no model call; a refusal: insufficient; an API error: LLMUnavailableError


def test_US_7_T_1_no_lines_skips_the_model() -> None:
    llm = FakeLLM(say(("Should not be asked.", [1])))

    result = summarize(llm, lines=[])

    assert (result.status, result.sentences) == ("insufficient_evidence", [])
    assert llm.calls == []


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_US_7_T_1_refusal_or_cut_off_answer_is_insufficient(stop_reason: str) -> None:
    llm = FakeLLM(parsed=None, stop_reason=stop_reason)

    result = summarize(llm)

    assert (result.status, result.sentences) == ("insufficient_evidence", [])


REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(
    "error",
    [
        anthropic.APIConnectionError(request=REQUEST),
        anthropic.InternalServerError(
            "overloaded", response=httpx.Response(529, request=REQUEST), body=None
        ),
    ],
)
def test_US_7_T_1_api_errors_raise_llm_unavailable(error: Exception) -> None:
    with pytest.raises(LLMUnavailableError):
        summarize(FakeLLM(error=error))


# 8. a malformed block ID is rejected


@pytest.mark.parametrize("block_id", ["block-7", "blk_", "blk_12a", ""])
def test_US_7_T_1_rejects_a_malformed_block_id(block_id: str) -> None:
    with pytest.raises(
        ValueError, match=r"block_id must be an HDFS block or BGL node ID\."
    ):
        summarize_block(block_id, LINES, FakeLLM())
    with pytest.raises(
        ValueError, match=r"block_id must be an HDFS block or BGL node ID\."
    ):
        fetch_block_lines(FakeSearch([]), "file-a", block_id)
