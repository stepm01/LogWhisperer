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
- ``yes_no``: a leading yes/no. Otherwise the answer is split into clauses (at
  punctuation, "and", "but", "while", ...), and each reads as no (a negation
  such as "no", "none", "not", or a count of zero), yes (a positive count) or
  neither. The clauses most about the question decide: first those naming its
  level (the thing being counted), then those naming more of its block IDs and
  components. If none names any, all clauses do. Clauses that disagree make the
  answer unreadable. So for "Were any WARN lines logged?", "There are no WARN
  lines; 776 INFO lines were logged." is a no, and "There are 3 WARN lines and
  no ERROR lines." is a yes, whatever the other clause says.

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
# "line 12", "lines 12, 40 and 41", "lines 12-40", "lines 1,061", "L12": citations,
# not answers. A comma after a number separates cited lines unless 3 digits follow.
CITATION = re.compile(
    r"\blines?\s+#?\d+(?:,\d{3})*(?!\d)"
    r"(?:\s*(?:,|and|-|–|to|through)\s*#?\d+(?:,\d{3})*(?!\d))*"
    r"|\bL\d+\b",
    re.IGNORECASE,
)
# A number may end a sentence ("776."), but "1.5" and "v2" aren't whole numbers.
NUMBER = re.compile(r"(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d+)(?!\w|\.\d)")
WORD = re.compile(r"[a-z]+")
YES_NO_START = re.compile(r"^\W*(yes|no)\b", re.IGNORECASE)
NEGATION = re.compile(r"\b(no|none|not|never|zero)\b|n't\b", re.IGNORECASE)
# Clauses end at sentence or list punctuation followed by a space (so "1,061" and
# "dfs.FSDataset" stay whole), at "and", or at a contrasting "but", "while",
# "whereas" or "although". Citations and times are removed first, so "lines 12
# and 40" or "between 21:00 and 21:10" don't split a clause.
CLAUSE_BREAK = re.compile(
    r"[.;,:]\s+|\s+(?:and|but|while|whereas|although)\s+", re.IGNORECASE
)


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
    try:
        parsed = datetime.strptime(
            match["hdfs_date"] + match["hdfs_time"], "%y%m%d%H%M%S"
        )
    except ValueError:
        # Not a real time ("081111 250000"): unreadable, so the answer is wrong.
        return None
    return parsed.isoformat()


def _clause_says(clause: str) -> bool | None:
    """One clause's answer: False if it negates, True for a positive count."""
    if NEGATION.search(clause):
        return False
    count = extract_count(clause)
    return None if count is None else count > 0


def _levels(text: str) -> set[str]:
    return {"WARN" if level == "WARNING" else level for level in LEVEL.findall(text)}


def _scope_terms(text: str) -> set[str]:
    return set(BLOCK_ID.findall(text)) | set(COMPONENT.findall(text))


def _clauses(text: str) -> list[str]:
    """The answer's clauses, after removing citations and times (see CLAUSE_BREAK)."""
    for pattern in (CITATION, TIMESTAMP, DATE, CLOCK):
        text = pattern.sub(" ", text)
    return [clause for clause in CLAUSE_BREAK.split(text) if clause.strip()]


def _most_relevant(clauses: list[str], question: str) -> list[str]:
    """The clauses most about the question, or [] if none names anything it asks.

    A clause naming the question's level (what is counted) beats one that
    doesn't; then naming more of its block IDs and components wins.
    """
    levels, scope = _levels(question), _scope_terms(question)
    ranked = [
        ((bool(levels & _levels(c)), len(scope & _scope_terms(c))), c) for c in clauses
    ]
    best = max((rank for rank, _ in ranked), default=(False, 0))
    if best == (False, 0):
        return []
    return [clause for rank, clause in ranked if rank == best]


def extract_yes_no(text: str, question: str = "") -> bool | None:
    """True for yes, False for no, None if the answer doesn't say or contradicts itself.

    ``question`` lets clauses about the asked-for subject outweigh clauses about
    something else.
    """
    start = YES_NO_START.match(text)
    if start:
        return start.group(1).lower() == "yes"
    clauses = _clauses(text)
    for group in (_most_relevant(clauses, question), clauses):
        verdicts = {_clause_says(clause) for clause in group} - {None}
        if len(verdicts) == 1:
            return verdicts.pop()
        if len(verdicts) > 1:
            return None  # mixed yes and no: unreadable rather than guessed
    return None


def is_correct(
    answer_type: str, expected: Any, answer: str, question: str = ""
) -> tuple[bool, Any]:
    """Whether ``answer`` matches ``expected``, and the value read from the answer.

    ``question`` is only used by ``yes_no``, to find the clauses that answer it.
    """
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
        got = extract_yes_no(answer, question)
        return got is expected, got
    raise ValueError(f"Unknown answer_type {answer_type!r}")
