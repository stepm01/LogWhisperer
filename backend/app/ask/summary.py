"""Root-cause summary of one flagged block, with cited lines (US-7-T-1).

Only the block's own lines go to the model. Its answer is checked in code:
every sentence must cite lines that were sent, there are at most five, and
when nothing holds up the result says there isn't enough evidence.
"""

import re
from typing import Any, Literal

import anthropic
from pydantic import BaseModel

from app.ask.query_agent import LLMUnavailableError, llm_model
from app.models import LogLine
from app.search.mapping import INDEX_NAME

MAX_LINES = 200
MAX_SENTENCES = 5
MAX_TOKENS = 16_000
_BLOCK_ID = re.compile(r"blk_-?\d+")

Status = Literal["summarized", "insufficient_evidence"]

SYSTEM_PROMPT = """You explain why a block in a Hadoop HDFS log looks unusual.

You get every log line that mentions one block, in order. Each line shows:
line number | timestamp (UTC) | level | component | event ID | message.

A normal block's life usually looks like this:
1. NameSystem.allocateBlock: the block is allocated for a file.
2. Receiving block ... src: ... dest: ...: DataNodes receive it (usually 3 replicas).
3. PacketResponder ... for block ... terminating: each receiver finishes.
4. NameSystem.addStoredBlock ... blockMap updated: the NameNode records each replica.
5. Later, possibly: deleting or replicating the block.
Unusual blocks often have exceptions or WARN lines, missing steps (for example, fewer
stored replicas than received ones), repeated retries, or deletes that fail.

Write at most 5 short sentences on what probably went wrong. Every sentence must cite
the line numbers it relies on, and only line numbers you were given. Don't guess
beyond what the lines show. If the lines don't show a likely cause, answer with
status "insufficient_evidence" and no sentences."""


class SummarySentence(BaseModel):
    """One claim and the line numbers it relies on."""

    text: str
    line_nos: list[int]


class GeneratedSummary(BaseModel):
    """What the model returns (structured output)."""

    status: Status
    sentences: list[SummarySentence]


class SummaryResult(BaseModel):
    """A checked summary, or "insufficient_evidence" with no sentences."""

    status: Status
    sentences: list[SummarySentence] = []
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


def check_block_id(block_id: str) -> None:
    """Block IDs look like blk_123 or blk_-123, as in GET /api/logs."""
    if not _BLOCK_ID.fullmatch(block_id):
        raise ValueError("block_id must look like blk_123.")


def build_block_query(file_id: str, block_id: str) -> dict[str, Any]:
    """Every line of one block in one file, in line order."""
    return {
        "query": {
            "bool": {
                "filter": [
                    {"term": {"file_id": file_id}},
                    {"term": {"block_ids": block_id}},
                ]
            }
        },
        "sort": [{"line_no": "asc"}],
        "size": MAX_LINES,
    }


def fetch_block_lines(client: Any, file_id: str, block_id: str) -> list[LogLine]:
    """The block's lines from the logs index, at most MAX_LINES, by line number."""
    check_block_id(block_id)
    response = client.search(
        index=INDEX_NAME, body=build_block_query(file_id, block_id)
    )
    return [LogLine.model_validate(hit["_source"]) for hit in response["hits"]["hits"]]


def format_lines(lines: list[LogLine]) -> str:
    """One line per log line: number | time | level | component | event | message."""
    rows = []
    for line in lines:
        time = line.timestamp.strftime("%Y-%m-%d %H:%M:%S") if line.timestamp else "-"
        message = line.message if line.message is not None else line.raw
        rows.append(
            f"{line.line_no} | {time} | {line.level or '-'} | {line.component or '-'}"
            f" | {line.event_id or '-'} | {message}"
        )
    return "\n".join(rows)


def check_sentences(
    sentences: list[SummarySentence], allowed: set[int]
) -> list[SummarySentence]:
    """Keep sentences that cite only lines that were sent; at most MAX_SENTENCES."""
    kept = [
        s
        for s in sentences
        if s.text.strip() and s.line_nos and all(n in allowed for n in s.line_nos)
    ]
    return kept[:MAX_SENTENCES]


def summarize_block(
    block_id: str,
    lines: list[LogLine],
    client: anthropic.Anthropic,
    model: str | None = None,
) -> SummaryResult:
    """Ask the model for a cited summary of one block's lines, then check it.

    No lines means "insufficient_evidence" without a model call. API failures
    raise LLMUnavailableError.
    """
    check_block_id(block_id)
    model = model or llm_model()
    if not lines:
        return SummaryResult(status="insufficient_evidence", model=model)

    try:
        response = client.messages.parse(
            model=model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": f"Block {block_id}, {len(lines)} lines:\n{format_lines(lines)}",
                }
            ],
            output_format=GeneratedSummary,
        )
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as error:
        raise LLMUnavailableError("The language model is unavailable.") from error

    usage = {
        "model": model,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }
    generated = response.parsed_output
    if (
        response.stop_reason in ("refusal", "max_tokens")
        or generated is None
        or generated.status == "insufficient_evidence"
    ):
        return SummaryResult(status="insufficient_evidence", **usage)

    kept = check_sentences(generated.sentences, {line.line_no for line in lines})
    if not kept:
        return SummaryResult(status="insufficient_evidence", **usage)
    return SummaryResult(status="summarized", sentences=kept, **usage)
