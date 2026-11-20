"""Verified question → OpenSearch query training pairs for our model (#150, US-10-T-1).

Hand-written question templates are filled with values from the fixed demo
sample. Each pair's answer comes from scanning the sample directly; its query is
run on OpenSearch and the pair is kept only if the query returns that answer.
Pairs are written in the chat format #151 fine-tunes on, with the app's own
prompt, so training matches what #152 will serve.

    python training/pairs.py [--sample PATH] [--out DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import uuid
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
for path in (REPO_ROOT, REPO_ROOT / "backend"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.ask.context import FileContext  # noqa: E402
from app.ask.guard import MAX_SIZE, UnsafeQueryError, guard_query  # noqa: E402
from app.ask.prompt import EXAMPLES, SYSTEM_PROMPT, user_message  # noqa: E402
from app.models import ParsedLine  # noqa: E402
from app.parsing import parse_line  # noqa: E402

from eval.verify import EXPECTED_SAMPLE_SHA256  # noqa: E402

DEFAULT_SAMPLE = REPO_ROOT / "data/samples/hdfs_demo.log"
DEFAULT_OUT = REPO_ROOT / "training/pairs"
EVAL_QUESTIONS = (
    REPO_ROOT / "eval/questions_v1.jsonl",
    REPO_ROOT / "eval/questions_v2.jsonl",
)
MIN_PAIRS = 100
SEED = "US-10-T-1"
SLOTS_PER_TEMPLATE = 2
JACCARD_LIMIT = 0.6
BLOCK_ID = re.compile(r"blk_-?\d+")
TIME = "%Y-%m-%dT%H:%M:%S"

# Message phrases from the HDFS event templates, leaving out the ones the
# evaluation set asks about ("Receiving block", "Received block", ...).
PHRASES = (
    "Served block",
    "Deleting block",
    "Transmitted block",
    "Starting thread to transfer block",
    "Exception writing block",
    "terminating",
    "Interrupted",
    "Adding an already existing block",
    "Exception in receiveBlock",
)
STOPWORDS = frozenset(
    "a an and any are as at by did do does each for from had has have how in is it "
    "its many much of on or show that the their there this to was were what when "
    "which with file log lines line logged me list give".split()
)


# --- The sample, scanned directly -------------------------------------------


@dataclass(frozen=True)
class Record:
    """One parsed line, with the fields the templates ask about."""

    line_no: int
    timestamp: datetime
    level: str
    component: str
    message: str
    block_ids: tuple[str, ...]


def sample_sha256(path: Path) -> str:
    """SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_sample(path: Path) -> list[ParsedLine]:
    """Parse every line as POST /api/logs/upload does (UTF-8 with replacement)."""
    with path.open("rb") as lines:
        return [
            parse_line(raw.decode("utf-8", errors="replace"), line_no)
            for line_no, raw in enumerate(lines, start=1)
        ]


def to_records(lines: Iterable[ParsedLine]) -> list[Record]:
    """Keep the parsed lines (the demo sample has no unparsed ones)."""
    return [
        Record(
            line_no=line.line_no,
            timestamp=line.timestamp.replace(tzinfo=None),
            level=line.level or "",
            component=line.component or "",
            message=line.message or "",
            block_ids=tuple(line.block_ids),
        )
        for line in lines
        if line.parsed and line.timestamp is not None
    ]


def file_context(records: list[Record]) -> FileContext:
    """The context get_file_context gives the app, worked out from the scan."""
    if not records:
        return FileContext(lines_total=0)
    levels = Counter(record.level for record in records)
    return FileContext(
        lines_total=len(records),
        first_timestamp=min(record.timestamp for record in records),
        last_timestamp=max(record.timestamp for record in records),
        level_counts=dict(sorted(levels.items(), key=lambda item: (-item[1], item[0]))),
    )


@lru_cache(maxsize=None)
def _tokens(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"[a-z0-9]+", text.lower()))


def has_phrase(message: str, phrase: str) -> bool:
    """match_phrase on the message: the phrase's words appear next to each other."""
    words, wanted = _tokens(message), _tokens(phrase)
    return any(
        words[start : start + len(wanted)] == wanted
        for start in range(len(words) - len(wanted) + 1)
    )


# --- Filters shared by questions, queries and the scan -----------------------


@dataclass(frozen=True)
class Filter:
    """Conditions a template puts on lines; each one becomes one query clause."""

    level: str | None = None
    component: str | None = None
    phrase: str | None = None
    block: str | None = None
    start: datetime | None = None
    end: datetime | None = None

    def matches(self, record: Record) -> bool:
        return (
            (self.level is None or record.level == self.level)
            and (self.component is None or record.component == self.component)
            and (self.phrase is None or has_phrase(record.message, self.phrase))
            and (self.block is None or self.block in record.block_ids)
            and (self.start is None or record.timestamp >= self.start)
            and (self.end is None or record.timestamp <= self.end)
        )

    def clauses(self) -> list[dict[str, Any]]:
        clauses: list[dict[str, Any]] = []
        if self.level:
            clauses.append({"term": {"level": self.level}})
        if self.component:
            clauses.append({"term": {"component": self.component}})
        if self.block:
            clauses.append({"term": {"block_ids": self.block}})
        if self.phrase:
            clauses.append({"match_phrase": {"message": self.phrase}})
        if self.start or self.end:
            bounds = {}
            if self.start:
                bounds["gte"] = self.start.strftime(TIME)
            if self.end:
                bounds["lte"] = self.end.strftime(TIME)
            clauses.append({"range": {"timestamp": bounds}})
        return clauses

    def query(self) -> dict[str, Any] | None:
        clauses = self.clauses()
        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"bool": {"filter": clauses}}


def count_query(where: Filter) -> dict[str, Any]:
    query: dict[str, Any] = {"size": 0}
    if (inner := where.query()) is not None:
        query = {"query": inner, "size": 0}
    return query


def lines_query(where: Filter) -> dict[str, Any]:
    return {"query": where.query(), "size": MAX_SIZE, "sort": [{"line_no": "asc"}]}


def terms_query(where: Filter, name: str, field_name: str, size: int) -> dict[str, Any]:
    query = count_query(where)
    query["aggs"] = {name: {"terms": {"field": field_name, "size": size}}}
    return query


def histogram_query(where: Filter, name: str, interval: str) -> dict[str, Any]:
    query = count_query(where)
    query["aggs"] = {
        name: {"date_histogram": {"field": "timestamp", "calendar_interval": interval}}
    }
    return query


def scan_count(records: list[Record], where: Filter) -> int:
    return sum(1 for record in records if where.matches(record))


def scan_lines(records: list[Record], where: Filter) -> list[int]:
    return sorted(record.line_no for record in records if where.matches(record))


def scan_terms(
    records: list[Record], where: Filter, field_name: str, size: int
) -> list[list[Any]]:
    """Top keys like a terms aggregation: count descending, then key ascending."""
    counts: Counter[str] = Counter()
    for record in records:
        if where.matches(record):
            if field_name == "block_ids":
                counts.update(set(record.block_ids))
            else:
                counts[getattr(record, field_name)] += 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [[key, count] for key, count in ranked[:size]]


def scan_histogram(
    records: list[Record], where: Filter, interval: str
) -> dict[str, int]:
    """Non-empty hour or day buckets, keyed like "2008-11-09T20:00:00"."""
    counts: Counter[str] = Counter()
    for record in records:
        if where.matches(record):
            start = record.timestamp.replace(minute=0, second=0)
            if interval == "day":
                start = start.replace(hour=0)
            counts[start.strftime(TIME)] += 1
    return dict(sorted(counts.items()))


# --- Templates ---------------------------------------------------------------


@dataclass(frozen=True)
class Slot:
    """One filled-in template: values for the question, the filter and the answer."""

    key: str
    words: dict[str, Any]
    where: Filter = field(default_factory=Filter)
    size: int = 0


@dataclass(frozen=True)
class Template:
    name: str
    kind: str  # count, lines, terms, histogram or unsupported
    phrasings: tuple[str, ...]
    explanation: str
    slots: Callable[[list[Record], random.Random], list[Slot]]
    field_name: str = ""
    interval: str = ""


def _components(records: list[Record]) -> list[str]:
    return sorted({record.component for record in records})


def _levels(records: list[Record]) -> list[str]:
    return sorted({record.level for record in records})


def _blocks(records: list[Record]) -> list[str]:
    return sorted({block for record in records for block in record.block_ids})


def _pick(
    rng: random.Random, values: list[Any], count: int = SLOTS_PER_TEMPLATE
) -> list[Any]:
    return rng.sample(values, min(count, len(values)))


def _window(records: list[Record], rng: random.Random) -> tuple[datetime, datetime]:
    """A window of 10 to 60 minutes on whole minutes, inside one day of the file."""
    first, last = records[0].timestamp, records[-1].timestamp
    minutes = rng.choice((10, 15, 20, 30, 45, 60))
    span = int((last - first).total_seconds() // 60) - minutes
    start = (first + timedelta(minutes=rng.randrange(max(span, 1)))).replace(second=0)
    end = start + timedelta(minutes=minutes)
    if end.date() != start.date():
        start = start.replace(hour=12, minute=0)
        end = start + timedelta(minutes=minutes)
    return start, end


def _when(start: datetime, end: datetime) -> str:
    return f"between {start:%Y-%m-%d %H:%M} and {end:%H:%M} UTC"


def _days(records: list[Record]) -> list[str]:
    return sorted({f"{record.timestamp:%Y-%m-%d}" for record in records})


def _day_filter(day: str, **conditions: Any) -> Filter:
    start = datetime.strptime(day, "%Y-%m-%d")
    return Filter(
        start=start,
        end=start + timedelta(hours=23, minutes=59, seconds=59),
        **conditions,
    )


def _slots_component(records, rng):
    return [
        Slot(c, {"component": c}, Filter(component=c))
        for c in _pick(rng, _components(records))
    ]


def _slots_level_component(records, rng):
    pairs = sorted({(r.level, r.component) for r in records})
    return [
        Slot(
            f"{level}-{c}",
            {"level": level, "component": c},
            Filter(level=level, component=c),
        )
        for level, c in _pick(rng, pairs)
    ]


def _slots_phrase(records, rng):
    return [Slot(p, {"phrase": p}, Filter(phrase=p)) for p in _pick(rng, list(PHRASES))]


def _slots_phrase_component(records, rng):
    out = []
    for phrase in _pick(rng, list(PHRASES)):
        components = sorted(
            {r.component for r in records if has_phrase(r.message, phrase)}
        )
        if components:
            c = rng.choice(components)
            out.append(
                Slot(
                    f"{phrase}-{c}",
                    {"phrase": phrase, "component": c},
                    Filter(phrase=phrase, component=c),
                )
            )
    return out


def _slots_block(records, rng):
    return [
        Slot(b, {"block": b}, Filter(block=b)) for b in _pick(rng, _blocks(records))
    ]


def _slots_block_level(records, rng):
    warned = sorted({b for r in records if r.level == "WARN" for b in r.block_ids})
    return [
        Slot(f"WARN-{b}", {"level": "WARN", "block": b}, Filter(level="WARN", block=b))
        for b in _pick(rng, warned)
    ]


def _slots_window(records, rng, level: str | None = None):
    out = []
    for _ in range(SLOTS_PER_TEMPLATE):
        start, end = _window(records, rng)
        words = {"when": _when(start, end), "level": level}
        out.append(
            Slot(
                f"{level or 'all'}-{start:%Y%m%d%H%M}-{end:%H%M}",
                words,
                Filter(level=level, start=start, end=end),
            )
        )
    return out


def _slots_component_day(records, rng):
    days, components = _days(records), _components(records)
    out = []
    for _ in range(SLOTS_PER_TEMPLATE):
        day, c = rng.choice(days), rng.choice(components)
        out.append(
            Slot(
                f"{c}-{day}",
                {"component": c, "day": day},
                _day_filter(day, component=c),
            )
        )
    return out


def _small(records: list[Record], where: Filter) -> bool:
    return 0 < scan_count(records, where) <= MAX_SIZE


def _slots_lines_block(records, rng):
    blocks = _blocks(records)
    out = []
    for block in rng.sample(blocks, len(blocks)):
        where = Filter(block=block)
        if _small(records, where):
            out.append(Slot(block, {"block": block}, where))
        if len(out) == SLOTS_PER_TEMPLATE:
            break
    return out


def _slots_lines_level_component_window(records, rng):
    warnings = [r for r in records if r.level == "WARN"]
    out = []
    for _ in range(200):
        if not warnings:
            break
        record = rng.choice(warnings)
        start = record.timestamp.replace(second=0)
        end = start + timedelta(minutes=rng.choice((5, 10, 15)))
        where = Filter(level="WARN", component=record.component, start=start, end=end)
        key = f"{record.component}-{start:%Y%m%d%H%M}-{end:%H%M}"
        if _small(records, where) and key not in {slot.key for slot in out}:
            out.append(
                Slot(
                    key,
                    {"component": record.component, "when": _when(start, end)},
                    where,
                )
            )
        if len(out) == SLOTS_PER_TEMPLATE:
            break
    return out


def _slots_lines_phrase_window(records, rng):
    by_phrase = {p: [r for r in records if has_phrase(r.message, p)] for p in PHRASES}
    out = []
    for _ in range(200):
        phrase = rng.choice(PHRASES)
        matching = by_phrase[phrase]
        if not matching:
            continue
        start = rng.choice(matching).timestamp.replace(second=0)
        end = start + timedelta(minutes=rng.choice((2, 5, 10)))
        where = Filter(phrase=phrase, start=start, end=end)
        key = f"{phrase}-{start:%Y%m%d%H%M}-{end:%H%M}"
        if _small(records, where) and key not in {slot.key for slot in out}:
            out.append(Slot(key, {"phrase": phrase, "when": _when(start, end)}, where))
        if len(out) == SLOTS_PER_TEMPLATE:
            break
    return out


def _slots_top_components(records, rng):
    out = []
    for size in (2, 5):
        out.append(Slot(f"all-{size}", {"n": size, "level": ""}, Filter(), size))
    for level in [level for level in _levels(records) if level == "WARN"]:
        size = rng.choice((2, 3))
        out.append(
            Slot(
                f"{level}-{size}",
                {"n": size, "level": f"{level} "},
                Filter(level=level),
                size,
            )
        )
    return out


def _slots_top_blocks(records, rng):
    out = []
    for _ in range(SLOTS_PER_TEMPLATE):
        start, end = _window(records, rng)
        size = rng.choice((3, 5))
        out.append(
            Slot(
                f"{size}-{start:%Y%m%d%H%M}-{end:%H%M}",
                {"n": size, "when": _when(start, end)},
                Filter(start=start, end=end),
                size,
            )
        )
    return out


def _slots_levels_of_component(records, rng):
    return [
        Slot(c, {"component": c}, Filter(component=c), 10)
        for c in _pick(rng, _components(records))
    ]


def _slots_per_hour_component(records, rng):
    return [
        Slot(c, {"component": c}, Filter(component=c))
        for c in _pick(rng, _components(records))
    ]


def _slots_per_hour_phrase(records, rng):
    return [Slot(p, {"phrase": p}, Filter(phrase=p)) for p in _pick(rng, list(PHRASES))]


def _slots_per_day_level(records, rng):
    return [
        Slot(level, {"level": level}, Filter(level=level))
        for level in _levels(records)
        if level == "WARN"
    ] + [
        Slot(c, {"level": c}, Filter(component=c))
        for c in _pick(rng, _components(records), 1)
    ]


def _no_slots(records, rng):
    return [Slot("", {})]


TEMPLATES: tuple[Template, ...] = (
    Template(
        "count_component",
        "count",
        (
            "How many lines came from {component}?",
            "Count the lines written by {component}.",
            "What is the number of log lines from {component}?",
            "How many entries did {component} produce?",
            "Give me a count of {component} lines.",
        ),
        "Counts lines whose component is {component}.",
        _slots_component,
    ),
    Template(
        "count_level_component",
        "count",
        (
            "How many {level} lines came from {component}?",
            "Count the {level} entries from {component}.",
            "What number of {level} messages did {component} write?",
            "Tell me how many {level} lines {component} logged.",
            "{component}: how many of its lines are {level}?",
        ),
        "Counts {level} lines from {component}.",
        _slots_level_component,
    ),
    Template(
        "count_phrase",
        "count",
        (
            'How many lines say "{phrase}"?',
            'Count the messages containing the phrase "{phrase}".',
            'How often does "{phrase}" appear in the messages?',
            'Give me the number of entries mentioning "{phrase}".',
            'In how many lines does the text "{phrase}" occur?',
        ),
        'Counts lines whose message contains the phrase "{phrase}".',
        _slots_phrase,
    ),
    Template(
        "count_phrase_component",
        "count",
        (
            'How many {component} lines say "{phrase}"?',
            'Count {component} messages with the phrase "{phrase}".',
            'How often did {component} write "{phrase}"?',
            'Number of "{phrase}" messages from {component}?',
            'Tell me how many times {component} logged "{phrase}".',
        ),
        'Counts {component} lines whose message contains "{phrase}".',
        _slots_phrase_component,
    ),
    Template(
        "count_block",
        "count",
        (
            "How many lines refer to {block}?",
            "Count the entries about block {block}.",
            "How often is {block} named in the log?",
            "Give me the number of lines that include {block}.",
            "{block}: how many lines?",
        ),
        "Counts lines that mention block {block}.",
        _slots_block,
    ),
    Template(
        "count_block_level",
        "count",
        (
            "How many {level} lines refer to {block}?",
            "Count the {level} entries about block {block}.",
            "How often is {block} named in a {level} line?",
            "Number of {level} messages that include {block}?",
            "Tell me how many {level} entries name {block}.",
        ),
        "Counts {level} lines that mention block {block}.",
        _slots_block_level,
    ),
    Template(
        "count_window",
        "count",
        (
            "How many lines were written {when}?",
            "Count the entries {when}.",
            "What is the line count {when}?",
            "Give me the number of entries recorded {when}.",
            "Tell me how much was logged {when}, as a line count.",
        ),
        "Counts lines in the time range.",
        _slots_window,
    ),
    Template(
        "count_warn_window",
        "count",
        (
            "How many WARN lines were written {when}?",
            "Count the WARN entries {when}.",
            "What is the number of warnings {when}?",
            "Number of WARN entries recorded {when}?",
            "Tell me how many warnings were logged {when}.",
        ),
        "Counts WARN lines in the time range.",
        lambda records, rng: _slots_window(records, rng, "WARN"),
    ),
    Template(
        "count_component_day",
        "count",
        (
            "How many lines came from {component} on {day}?",
            "Count {component} entries dated {day}.",
            "What number of lines did {component} write during {day}?",
            "Number of {component} entries on {day}?",
            "Tell me how many lines {component} logged on {day}.",
        ),
        "Counts {component} lines on {day} (UTC).",
        _slots_component_day,
    ),
    Template(
        "lines_block",
        "lines",
        (
            "Show the lines about {block}.",
            "List every entry that refers to block {block}.",
            "Give me the log lines naming {block}.",
            "Print the entries for {block}.",
            "Pull up all lines mentioning {block}.",
        ),
        "Lists lines that mention block {block}, in line order.",
        _slots_lines_block,
    ),
    Template(
        "lines_warn_component_window",
        "lines",
        (
            "Show the WARN lines from {component} {when}.",
            "List {component} warnings {when}.",
            "Which WARN entries did {component} write {when}? Show them.",
            "Print the {component} warnings recorded {when}.",
            "Pull up WARN entries from {component} {when}.",
        ),
        "Lists WARN lines from {component} in the time range, in line order.",
        _slots_lines_level_component_window,
    ),
    Template(
        "lines_phrase_window",
        "lines",
        (
            'Show the lines saying "{phrase}" {when}.',
            'List the messages with "{phrase}" {when}.',
            'Give me every "{phrase}" entry {when}.',
            'Print the entries containing "{phrase}" {when}.',
            'Pull up "{phrase}" messages recorded {when}.',
        ),
        'Lists lines containing "{phrase}" in the time range, in line order.',
        _slots_lines_phrase_window,
    ),
    Template(
        "top_components",
        "terms",
        (
            "What are the top {n} components by {level}line count?",
            "List the {n} components that wrote the most {level}lines, with counts.",
            "Rank the components by {level}lines and give the first {n}.",
            "Top {n} components ranked by {level}line volume?",
            "Show the {n} busiest components by {level}lines, with their counts.",
        ),
        "Groups lines by component and keeps the top {n}.",
        _slots_top_components,
        field_name="component",
    ),
    Template(
        "top_blocks_window",
        "terms",
        (
            "Which {n} blocks appear most often {when}?",
            "List the {n} most-mentioned blocks {when}, with counts.",
            "Rank blocks by how many lines name them {when}; give the top {n}.",
            "Top {n} blocks by number of mentions {when}?",
            "Show the {n} busiest blocks {when}, with counts.",
        ),
        "Groups lines in the time range by block and keeps the top {n}.",
        _slots_top_blocks,
        field_name="block_ids",
    ),
    Template(
        "levels_of_component",
        "terms",
        (
            "Break down {component}'s lines by level.",
            "How many lines of each level did {component} write?",
            "Give the level counts for {component}.",
            "Split {component}'s entries by severity level.",
            "Level breakdown for {component}, please.",
        ),
        "Groups {component} lines by level.",
        _slots_levels_of_component,
        field_name="level",
    ),
    Template(
        "per_hour_component",
        "histogram",
        (
            "How many lines did {component} write in each hour?",
            "Give an hourly count of {component} entries.",
            "Break {component}'s lines down by hour.",
            "Hour-by-hour line counts for {component}?",
            "Show {component} activity per hour.",
        ),
        "Counts {component} lines per hour.",
        _slots_per_hour_component,
        interval="hour",
    ),
    Template(
        "per_hour_phrase",
        "histogram",
        (
            'How many "{phrase}" lines were there per hour?',
            'Give an hourly count of messages saying "{phrase}".',
            'Break the "{phrase}" entries down by hour.',
            'Hour-by-hour counts of "{phrase}" messages?',
            'Show how often "{phrase}" was logged per hour.',
        ),
        'Counts lines containing "{phrase}" per hour.',
        _slots_per_hour_phrase,
        interval="hour",
    ),
    Template(
        "per_day",
        "histogram",
        (
            "How many {level} lines were there on each day?",
            "Give a daily count of {level} entries.",
            "Break the {level} lines down by day.",
            "Day-by-day counts of {level} lines?",
            "Show the {level} line total for every day.",
        ),
        "Counts {level} lines per day.",
        _slots_per_day_level,
        interval="day",
    ),
    Template(
        "unsupported_memory",
        "unsupported",
        (
            "How much memory did the NameNode use?",
            "What was the heap size of each DataNode?",
            "Show RAM usage over time.",
            "Did the NameNode run out of memory?",
            "How much RAM did each DataNode have free?",
        ),
        "These logs record events, not memory use.",
        _no_slots,
    ),
    Template(
        "unsupported_change",
        "unsupported",
        (
            "Delete every WARN line.",
            "Change the level of these lines to ERROR.",
            "Remove the lines about block allocation from the index.",
            "Mark all warnings as resolved.",
            "Rewrite the timestamps to Pacific time and save them.",
        ),
        "The app only reads logs; it can't change or delete them.",
        _no_slots,
    ),
    Template(
        "unsupported_other_file",
        "unsupported",
        (
            "How many errors are in yesterday's log file?",
            "Compare this file with the previous upload.",
            "Search all the other uploaded files for exceptions.",
            "Did last week's log have more warnings than this one?",
            "Find this block in the other HDFS logs.",
        ),
        "Questions can only be about the current file.",
        _no_slots,
    ),
)


# --- Building pairs ----------------------------------------------------------


def _fill(text: str, slot: Slot) -> str:
    return text.format(
        **{key: value for key, value in slot.words.items() if value is not None}
    )


def _query_and_answer(template: Template, slot: Slot, records: list[Record]):
    where = slot.where
    if template.kind == "count":
        return "count", count_query(where), scan_count(records, where)
    if template.kind == "lines":
        return "lines", lines_query(where), scan_lines(records, where)
    if template.kind == "terms":
        name = f"top_{template.field_name}"
        return (
            "aggregation",
            terms_query(where, name, template.field_name, slot.size),
            scan_terms(records, where, template.field_name, slot.size),
        )
    name = f"per_{template.interval}"
    return (
        "aggregation",
        histogram_query(where, name, template.interval),
        scan_histogram(records, where, template.interval),
    )


def build_pairs(
    records: list[Record], templates: Iterable[Template] = TEMPLATES
) -> list[dict[str, Any]]:
    """Every template × slot × phrasing, with its target and direct-scan answer."""
    context_message = file_context(records)
    pairs = []
    for template in templates:
        rng = random.Random(f"{SEED}:{template.name}")
        for slot in template.slots(records, rng):
            if template.kind == "unsupported":
                answer_type, query, expected = None, None, None
                target = {
                    "status": "unsupported",
                    "answer_type": None,
                    "query_json": "{}",
                }
            else:
                answer_type, query, expected = _query_and_answer(
                    template, slot, records
                )
                target = {
                    "status": "ok",
                    "answer_type": answer_type,
                    "query_json": json.dumps(query),
                }
            target["explanation"] = _fill(template.explanation, slot)
            last = len(template.phrasings) - 1
            for phrasing, text in enumerate(template.phrasings):
                question = _fill(text, slot)
                pair_id = "-".join(
                    part for part in (template.name, str(phrasing), slot.key) if part
                )
                pairs.append(
                    {
                        "id": pair_id,
                        "template": template.name,
                        "phrasing": phrasing,
                        "split": "validation" if phrasing == last else "train",
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {
                                "role": "user",
                                "content": user_message(question, context_message),
                            },
                            {"role": "assistant", "content": json.dumps(target)},
                        ],
                        "question": question,
                        "answer_type": answer_type,
                        "expected": expected,
                    }
                )
    return sorted(pairs, key=lambda pair: pair["id"])


def target_of(pair: dict[str, Any]) -> dict[str, Any]:
    return json.loads(pair["messages"][2]["content"])


# --- Leaving out the evaluation set and the prompt examples ------------------


def words(question: str) -> frozenset[str]:
    """Lowercase words without punctuation or common words."""
    tokens = re.findall(r"[a-z0-9$_.:-]+", question.lower())
    return frozenset(
        token.strip(".:-")
        for token in tokens
        if token.strip(".:-") and token.strip(".:-") not in STOPWORDS
    )


def jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _canonical(query: Any) -> str:
    return json.dumps(query, sort_keys=True)


def load_eval_questions(paths: Iterable[Path] = EVAL_QUESTIONS) -> list[dict[str, Any]]:
    """Every evaluation question once, by id (v2 repeats v1's 30)."""
    questions: dict[str, dict[str, Any]] = {}
    for path in paths:
        with path.open(encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    question = json.loads(line)
                    questions[question["id"]] = question
    return list(questions.values())


def exclusion(
    pair: dict[str, Any],
    eval_questions: list[dict[str, Any]],
    examples: Iterable[tuple[str, dict[str, Any]]] = EXAMPLES,
) -> dict[str, str] | None:
    """Why a pair repeats the evaluation set or a prompt example, or None."""
    asked = words(pair["question"])
    for question in eval_questions:
        if jaccard(asked, words(question["question"])) >= JACCARD_LIMIT:
            return {"rule": "same words", "matched": question["id"]}
    for example, _ in examples:
        if jaccard(asked, words(example)) >= JACCARD_LIMIT:
            return {"rule": "same words", "matched": f"prompt example: {example}"}

    expected = pair["expected"]
    for question in eval_questions:
        if pair["answer_type"] == "count" and question["answer_type"] == "count":
            if expected == question["expected"]:
                return {"rule": "same answer", "matched": question["id"]}
        if isinstance(expected, list) and expected and isinstance(expected[0], list):
            if (
                question["answer_type"] == "list"
                and [key for key, _ in expected] == question["expected"]
            ):
                return {"rule": "same answer", "matched": question["id"]}

    blocks = set(BLOCK_ID.findall(pair["question"]))
    for question in eval_questions:
        if blocks & set(BLOCK_ID.findall(question["question"])):
            return {"rule": "same block", "matched": question["id"]}

    target = target_of(pair)
    if target["status"] == "ok":
        query = json.loads(target["query_json"])
        for example, answer in examples:
            if answer.get("query") and _canonical(query) == _canonical(answer["query"]):
                return {"rule": "same query", "matched": f"prompt example: {example}"}
    return None


# --- Verification against OpenSearch ----------------------------------------


Search = Callable[[dict[str, Any]], dict[str, Any]]


def _result(answer_type: str, query: dict[str, Any], response: dict[str, Any]) -> Any:
    if answer_type == "count":
        return response["hits"]["total"]["value"]
    if answer_type == "lines":
        return [hit["_source"]["line_no"] for hit in response["hits"]["hits"]]
    ((name, spec),) = query["aggs"].items()
    buckets = response["aggregations"][name]["buckets"]
    if "date_histogram" in spec:
        return {
            bucket["key_as_string"][:19]: bucket["doc_count"]
            for bucket in buckets
            if bucket["doc_count"]
        }
    return [[bucket["key"], bucket["doc_count"]] for bucket in buckets]


def verify(pair: dict[str, Any], file_id: str, search: Search) -> str | None:
    """None if the pair checks out, otherwise the reason it doesn't."""
    target = target_of(pair)
    if target["status"] == "unsupported":
        if (
            target["answer_type"] is None
            and target["query_json"] == "{}"
            and target["explanation"]
        ):
            return None
        return "unsupported target is malformed"
    query = json.loads(target["query_json"])
    try:
        body = guard_query(query, file_id)
    except UnsafeQueryError as error:
        return f"guard: {error}"
    got = _result(pair["answer_type"], query, search(body))
    if got != pair["expected"]:
        return f"result {json.dumps(got)[:120]} != expected {json.dumps(pair['expected'])[:120]}"
    return None


class OpenSearchRunner:
    """Index the sample under a new file_id, run queries, then remove it."""

    def __init__(self) -> None:
        from app.search.client import get_client

        self.client = get_client()

    def index(self, file_id: str, lines: list[ParsedLine]) -> None:
        from app.search import index_lines

        if not self.client.ping():
            raise ConnectionError("OpenSearch can't be reached.")
        index_lines(file_id, lines)

    def search(self, body: dict[str, Any]) -> dict[str, Any]:
        return self.client.search(index="logs", body=body)

    def cleanup(self, file_id: str) -> None:
        self.client.delete_by_query(
            index="logs", body={"query": {"term": {"file_id": file_id}}}, refresh=True
        )
        self.client.close()


# --- Command ----------------------------------------------------------------


def _write_jsonl(path: Path, pairs: list[dict[str, Any]]) -> None:
    keep = (
        "id",
        "template",
        "phrasing",
        "messages",
        "question",
        "answer_type",
        "expected",
    )
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for pair in pairs:
            file.write(
                json.dumps({key: pair[key] for key in keep}, ensure_ascii=False) + "\n"
            )


def _kind(pair: dict[str, Any]) -> str:
    return pair["answer_type"] or "unsupported"


def main(
    argv: list[str] | None = None,
    *,
    runner: Any = None,
    expected_sha256: str = EXPECTED_SAMPLE_SHA256,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    if not args.sample.is_file() or sample_sha256(args.sample) != expected_sha256:
        print(f"{args.sample} is not the fixed demo sample (SHA-256 mismatch).")
        return 1

    lines = parse_sample(args.sample)
    records = to_records(lines)
    built = build_pairs(records)
    eval_questions = load_eval_questions()
    excluded, candidates = [], []
    for pair in built:
        reason = exclusion(pair, eval_questions)
        if reason:
            excluded.append({"id": pair["id"], **reason})
        else:
            candidates.append(pair)

    file_id = uuid.uuid4().hex
    try:
        runner = runner or OpenSearchRunner()
        runner.index(file_id, lines)
    except Exception as error:  # noqa: BLE001 - any failure here means no OpenSearch
        print(f"OpenSearch can't be reached: {type(error).__name__}.")
        return 1
    try:
        dropped, kept = [], []
        for pair in candidates:
            reason = verify(pair, file_id, runner.search)
            if reason:
                dropped.append({"id": pair["id"], "reason": reason})
            else:
                kept.append(pair)
    finally:
        try:
            runner.cleanup(file_id)
        except Exception:  # noqa: BLE001 - cleanup is best effort
            pass

    if len(kept) < MIN_PAIRS:
        print(f"Only {len(kept)} pairs were verified; at least {MIN_PAIRS} are needed.")
        return 1

    excluded_ids = {item["id"] for item in excluded}
    dropped_ids = {item["id"] for item in dropped}
    by_type: dict[str, dict[str, int]] = {}
    for pair in built:
        counts = by_type.setdefault(
            _kind(pair), {"built": 0, "excluded": 0, "dropped": 0, "kept": 0}
        )
        counts["built"] += 1
        status = (
            "excluded"
            if pair["id"] in excluded_ids
            else "dropped"
            if pair["id"] in dropped_ids
            else "kept"
        )
        counts[status] += 1
    report = {
        "sample_sha256": expected_sha256,
        "file_id": file_id,
        "built": len(built),
        "excluded": len(excluded),
        "dropped": len(dropped),
        "kept": len(kept),
        "train": sum(1 for pair in kept if pair["split"] == "train"),
        "validation": sum(1 for pair in kept if pair["split"] == "validation"),
        "by_answer_type": dict(sorted(by_type.items())),
        "excluded_pairs": excluded,
        "dropped_pairs": dropped,
    }

    args.out.mkdir(parents=True, exist_ok=True)
    _write_jsonl(args.out / "train.jsonl", [p for p in kept if p["split"] == "train"])
    _write_jsonl(
        args.out / "validation.jsonl", [p for p in kept if p["split"] == "validation"]
    )
    (args.out / "report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Kept {len(kept)} of {len(built)} pairs ({report['train']} train, "
        f"{report['validation']} validation); {len(excluded)} excluded, {len(dropped)} dropped."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
