"""Decide whether a plain-English answer matches an expected value, by answer type.

The ask API answers in sentences ("There are 776 lines between 21:00 and 21:10,
for example lines 12 and 40."), so each answer type pulls its own kind of value
out of the text instead of comparing strings:

- ``count``: the first number that isn't part of a time, date, block ID,
  component name or line citation; small number words ("two") count too.
- ``list``: the set of items of the same kind as the expected ones (levels,
  components, block IDs or numbers such as PIDs). Order doesn't matter; a
  missing or an extra item makes the answer wrong.
- ``time``: the first full timestamp, in ISO, "date time" or HDFS form.
- ``yes_no``: a leading yes/no, otherwise a negation ("no", "none", "not") or a
  count of zero means no, and a positive count means yes.

Anything the rules can't read counts as wrong, and the runner prints the answer
so a person can check it.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

NUMBER_WORDS = {
    "zero": 0, "no": 0, "none": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12,
}  # fmt: skip

BLOCK_ID = re.compile(r"blk_-?\d+")
# HDFS components look like "dfs.DataNode$PacketResponder": the last part starts
# with a capital, which keeps "e.g." and "i.e." out.
COMPONENT = re.compile(r"\b[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*)*\.[A-Z][A-Za-z0-9_$]*")
LEVEL = re.compile(r"\b(INFO|WARN(?:ING)?|ERROR|FATAL|DEBUG|TRACE)\b")
TIMESTAMP = re.compile(
    r"\b(?P<date>\d{4}-\d{2}-\d{2})[T ](?P<time>\d{2}:\d{2}:\d{2})"
    r"|\b(?P<hdfs_date>\d{6}) (?P<hdfs_time>\d{6})\b"
)
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
CLOCK = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
# "line 12", "lines 12, 40 and 41", "lines 12-40", "L12": citations, not answers.
CITATION = re.compile(
    r"\blines?\s+#?\d[\d,]*(?:\s*(?:,|and|-|–|to|through)\s*#?\d[\d,]*)*"
    r"|\bL\d+\b",
    re.IGNORECASE,
)
# A number may end a sentence ("776."), but "1.5" and "v2" aren't whole numbers.
NUMBER = re.compile(r"(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?!\w|\.\d)")
WORD = re.compile(r"[a-z]+")
YES_NO_START = re.compile(r"^\W*(yes|no)\b", re.IGNORECASE)
NEGATION = re.compile(r"\b(no|none|not|never|zero)\b|n't\b", re.IGNORECASE)


def _strip_non_answers(text: str) -> str:
    """Remove the parts of an answer whose digits aren't the answer itself."""
    for pattern in (CITATION, TIMESTAMP, DATE, CLOCK, BLOCK_ID, COMPONENT):
        text = pattern.sub(" ", text)
    return text


def extract_count(text: str) -> int | None:
    """The first number in the answer that isn't a time, ID or line citation."""
    cleaned = _strip_non_answers(text)
    candidates: list[tuple[int, int]] = [
        (match.start(), int(match.group().replace(",", "")))
        for match in NUMBER.finditer(cleaned)
    ]
    for match in WORD.finditer(cleaned.lower()):
        if match.group() in NUMBER_WORDS and match.group() != "no":
            candidates.append((match.start(), NUMBER_WORDS[match.group()]))
    if candidates:
        return min(candidates)[1]
    if re.search(r"\b(no|none|zero)\b", cleaned, re.IGNORECASE):
        return 0
    return None


def extract_items(text: str, expected: list[str]) -> set[str] | None:
    """Items in the answer of the same kind as the expected ones, or None if unknown."""
    kinds = {_item_kind(item) for item in expected}
    if not expected:
        # An expected empty list: any item of any kind makes the answer wrong.
        kinds = {"block", "level", "component"}
    if len(kinds) != 1 and expected:
        return None
    found: set[str] = set()
    for kind in kinds:
        if kind == "block":
            found |= set(BLOCK_ID.findall(text))
        elif kind == "level":
            found |= {
                "WARN" if level == "WARNING" else level for level in LEVEL.findall(text)
            }
        elif kind == "component":
            found |= set(COMPONENT.findall(text))
        elif kind == "number":
            cleaned = text
            for pattern in (CITATION, TIMESTAMP, DATE, CLOCK, BLOCK_ID, COMPONENT):
                cleaned = pattern.sub(" ", cleaned)
            found |= {n.replace(",", "") for n in NUMBER.findall(cleaned)}
    return found


def _item_kind(item: str) -> str:
    if BLOCK_ID.fullmatch(item):
        return "block"
    if LEVEL.fullmatch(item):
        return "level"
    if item.isdigit():
        return "number"
    if COMPONENT.fullmatch(item):
        return "component"
    return "other"


def extract_time(text: str) -> str | None:
    """The first full timestamp, as ``YYYY-MM-DDTHH:MM:SS``.

    Also reads "21:38:37 on 2008-11-09": one date plus a time with seconds.
    """
    match = TIMESTAMP.search(text)
    if match is None:
        dates = set(DATE.findall(text))
        clock = re.search(r"\b(\d{2}):(\d{2}):(\d{2})\b", text)
        return f"{dates.pop()}T{clock.group()}" if len(dates) == 1 and clock else None
    if match["date"]:
        return f"{match['date']}T{match['time']}"
    parsed = datetime.strptime(match["hdfs_date"] + match["hdfs_time"], "%y%m%d%H%M%S")
    return parsed.isoformat()


def extract_yes_no(text: str) -> bool | None:
    """True for yes, False for no, None if the answer doesn't say."""
    start = YES_NO_START.match(text)
    if start:
        return start.group(1).lower() == "yes"
    count = extract_count(text)
    if count is not None:
        return count > 0
    if NEGATION.search(text):
        return False
    return None


def is_correct(answer_type: str, expected: Any, answer: str) -> tuple[bool, Any]:
    """Whether ``answer`` matches ``expected``, and the value read from the answer."""
    if answer_type == "count":
        got: Any = extract_count(answer)
        return got == expected, got
    if answer_type == "list":
        items = extract_items(answer, expected)
        return items is not None and items == set(expected), sorted(
            items
        ) if items is not None else None
    if answer_type == "time":
        got = extract_time(answer)
        return got == expected, got
    if answer_type == "yes_no":
        got = extract_yes_no(answer)
        return got is expected, got
    raise ValueError(f"Unknown answer_type {answer_type!r}")
