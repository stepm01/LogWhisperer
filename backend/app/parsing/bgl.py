"""Parser for Loghub Blue Gene/L log lines."""

import re
from datetime import datetime

from app.block_ids import BGL_NODE_SOURCE, bgl_unit_id
from app.models import ParsedLine
from app.parsing.bgl_events import BglEventMatcher
from app.parsing.common import unparsed_line

_EVENT_MATCHER = BglEventMatcher()

BGL_LINE_PATTERN = re.compile(
    r"^(?:(?P<label>\S+)\s+)?"
    r"(?P<epoch>\d+)\s+"
    r"(?P<date>\d{4}\.\d{2}\.\d{2})\s+"
    rf"(?P<node>{BGL_NODE_SOURCE})\s+"
    r"(?P<time>\d{4}-\d{2}-\d{2}-\d{2}\.\d{2}\.\d{2}\.\d{6})\s+"
    r"(?P<node_repeat>\S+)\s+"
    r"(?P<type>\S+)\s+"
    r"(?P<component>\S+)\s+"
    r"(?P<level>INFO|WARNING|SEVERE|ERROR|FATAL|FAILURE)"
    r"(?:\s+(?P<message>.*))?$"
)


def parse_line(line: str, line_no: int) -> ParsedLine:
    """Parse one BGL line while keeping labels out of every parsed field."""
    content = line.rstrip("\r\n")
    match = BGL_LINE_PATTERN.fullmatch(content)
    if match is None:
        return unparsed_line(content, line_no)

    try:
        timestamp = datetime.strptime(match["time"], "%Y-%m-%d-%H.%M.%S.%f")
        date = datetime.strptime(match["date"], "%Y.%m.%d").date()
    except ValueError:
        return unparsed_line(content, line_no)
    if timestamp.date() != date:
        return unparsed_line(content, line_no)

    node = match["node"]
    message = match["message"] or ""
    return ParsedLine(
        line_no=line_no,
        timestamp=timestamp,
        pid=None,
        level=match["level"],
        component=match["component"],
        message=message,
        raw=content,
        parsed=True,
        block_ids=[bgl_unit_id(node)],
        event_id=_EVENT_MATCHER.match(message),
    )
