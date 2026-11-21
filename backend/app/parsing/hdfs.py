"""Parser for Loghub HDFS log lines."""

import re
from datetime import datetime

from app.block_ids import HDFS_BLOCK_ID_PATTERN
from app.models import ParsedLine
from app.parsing.common import unparsed_line
from app.parsing.events import EventMatcher

_EVENT_MATCHER = EventMatcher()

HDFS_LINE_PATTERN = re.compile(
    r"^(?P<date>\d{6})\s+"
    r"(?P<time>\d{6})\s+"
    r"(?P<pid>\d+)\s+"
    r"(?P<level>[A-Za-z]+)\s+"
    r"(?P<component>[^:\s]+):(?:[ \t](?P<message>.*))?$"
)
def parse_line(line: str, line_no: int) -> ParsedLine:
    """Parse one HDFS log line while always preserving its original text."""
    content = line.rstrip("\r\n")
    match = HDFS_LINE_PATTERN.fullmatch(content)
    if match is None:
        return unparsed_line(content, line_no)

    try:
        timestamp = datetime.strptime(
            match["date"] + match["time"],
            "%y%m%d%H%M%S",
        )
    except ValueError:
        return unparsed_line(content, line_no)

    message = match["message"] or ""
    return ParsedLine(
        line_no=line_no,
        timestamp=timestamp,
        pid=int(match["pid"]),
        level=match["level"].upper(),
        component=match["component"],
        message=message,
        raw=content,
        parsed=True,
        block_ids=HDFS_BLOCK_ID_PATTERN.findall(message),
        event_id=_EVENT_MATCHER.match(message),
    )
