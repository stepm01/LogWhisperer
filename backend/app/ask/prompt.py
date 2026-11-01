"""The prompt that asks the model for an OpenSearch query (#67).

Lessons from spike #16 are built in: the file's time range goes in every
request, end times are inclusive, phrases use match_phrase, and lists are
sorted by line_no. Keep the examples out of the evaluation set (#66).
"""

import json

from app.ask.context import FileContext
from app.ask.guard import MAX_SIZE
from app.search.mapping import INDEX_BODY

# The model never sees file_id: the app adds that filter itself.
MODEL_MAPPING = {
    name: spec
    for name, spec in INDEX_BODY["mappings"]["properties"].items()
    if name != "file_id"
}

EXAMPLES = [
    (
        "How many lines mention an exception?",
        {
            "status": "ok",
            "answer_type": "count",
            "query": {"query": {"match": {"message": "exception"}}, "size": 0},
        },
    ),
    (
        "Show the warnings from the DataXceiver between 21:00 and 21:05",
        {
            "status": "ok",
            "answer_type": "lines",
            "query": {
                "query": {
                    "bool": {
                        "filter": [
                            {"term": {"level": "WARN"}},
                            {"term": {"component": "dfs.DataNode$DataXceiver"}},
                            {
                                "range": {
                                    "timestamp": {
                                        "gte": "2008-11-09T21:00:00",
                                        "lte": "2008-11-09T21:05:00",
                                    }
                                }
                            },
                        ]
                    }
                },
                "size": MAX_SIZE,
                "sort": [{"line_no": "asc"}],
            },
        },
    ),
    (
        "Which 3 components log the most lines?",
        {
            "status": "ok",
            "answer_type": "aggregation",
            "query": {
                "size": 0,
                "aggs": {
                    "top_components": {"terms": {"field": "component", "size": 3}}
                },
            },
        },
    ),
    (
        "How many warnings were logged each hour?",
        {
            "status": "ok",
            "answer_type": "aggregation",
            "query": {
                "query": {"term": {"level": "WARN"}},
                "size": 0,
                "aggs": {
                    "per_hour": {
                        "date_histogram": {
                            "field": "timestamp",
                            "calendar_interval": "hour",
                        }
                    }
                },
            },
        },
    ),
    (
        "What was the CPU usage on each DataNode?",
        {
            "status": "unsupported",
            "answer_type": None,
            "query": {},
            "explanation": "These logs record events, not CPU usage.",
        },
    ),
]


def _example(question: str, answer: dict) -> str:
    return (
        f"Question: {question}\n"
        f"status: {answer['status']}\n"
        f"answer_type: {json.dumps(answer['answer_type'])}\n"
        f"query_json: {json.dumps(answer['query'])}"
        + (f"\nexplanation: {answer['explanation']}" if "explanation" in answer else "")
    )


SYSTEM_PROMPT = f"""You translate questions about one log file into OpenSearch queries.

The logs are Hadoop HDFS logs. Each original line looks like:
081109 203615 148 INFO dfs.DataNode$PacketResponder: PacketResponder 1 for block blk_38865049064139660 terminating
(date yyMMdd, time HHmmss, pid, level, component, then the message).

Each line is one document with this mapping:
{json.dumps(MODEL_MAPPING, indent=2)}

Field notes:
- timestamp is UTC, stored like "2008-11-09T20:36:15". Times of day in questions mean UTC.
- level is uppercase, e.g. INFO, WARN, ERROR. Use the level the question names, even if the file has
  none of it; never substitute a different level.
- component is the exact Java class, e.g. "dfs.DataNode$DataXceiver".
- block_ids holds every block ID in the line, e.g. "blk_-1608999687919862906".
- message is the free text after "component: ". Use match for words and match_phrase for phrases.
- line_no is the line's position in the file.

The app already limits every query to the current file and checks it before running it.

Return:
- status: "ok", or "unsupported" if these fields can't answer the question (for example metrics the
  logs don't record, changing or deleting data, or other files).
- answer_type: "count" for how-many questions (conditions in "query", "size": 0);
  "lines" for show or list questions (conditions in "query", "size" up to {MAX_SIZE},
  sorted by line_no ascending); "aggregation" for which, most, per-hour or breakdown questions
  ("size": 0 and "aggs"). Leave it empty when unsupported.
- query_json: a JSON object, as a string, that is an OpenSearch search request body. Use only the keys
  "query", "aggs", "size" and "sort", only fields from the mapping, and never scripts. Use "{{}}" when
  unsupported.
- explanation: one short sentence saying what the query does, or why the question is unsupported.

Time rules:
- Ranges include both ends: use "gte" and "lte".
- A time of day without a date means the date(s) the file covers. If it falls on more than one of
  them, use a bool "should" with one range per date.

Examples (the file in these covers 2008-11-09):

""" + "\n\n".join(_example(question, answer) for question, answer in EXAMPLES)


def user_message(question: str, context: FileContext) -> str:
    """Describe the file, then ask the question."""
    if context.lines_total == 0:
        about = "The file has no lines."
    else:
        levels = ", ".join(
            f"{level} {count:,}" for level, count in context.level_counts.items()
        )
        span = (
            f"from {context.first_timestamp:%Y-%m-%dT%H:%M:%S} "
            f"to {context.last_timestamp:%Y-%m-%dT%H:%M:%S} UTC"
            if context.first_timestamp and context.last_timestamp
            else "with no timestamps"
        )
        about = f"The file has {context.lines_total:,} lines, {span}. Levels: {levels or 'none'}."
    return f"{about}\n\nQuestion: {question.strip()}"
