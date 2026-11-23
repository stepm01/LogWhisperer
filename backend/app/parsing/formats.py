"""Choose one parser for an uploaded log file."""

from collections.abc import Callable, Sequence
from itertools import islice
from typing import Literal

from app.models import ParsedLine
from app.parsing.bgl import parse_line as parse_bgl_line
from app.parsing.common import unparsed_line
from app.parsing.hdfs import parse_line as parse_hdfs_line

LogFormat = Literal["hdfs", "bgl", "unknown"]
LineParser = Callable[[str, int], ParsedLine]
PROBE_NONBLANK_LINES = 20


def detect_format(lines: Sequence[str]) -> LogFormat:
    """Choose the parser with the most matches among the first probe lines."""
    nonblank = (line for line in lines if line.rstrip("\r\n").strip())
    candidates = list(islice(nonblank, PROBE_NONBLANK_LINES))
    hdfs_matches = sum(
        parse_hdfs_line(line, line_no).parsed
        for line_no, line in enumerate(candidates, start=1)
    )
    bgl_matches = sum(
        parse_bgl_line(line, line_no).parsed
        for line_no, line in enumerate(candidates, start=1)
    )
    if hdfs_matches == bgl_matches:
        return "unknown"
    return "hdfs" if hdfs_matches > bgl_matches else "bgl"


def parser_for(log_format: LogFormat) -> LineParser:
    """Return the one line parser selected for the complete upload."""
    if log_format == "hdfs":
        return parse_hdfs_line
    if log_format == "bgl":
        return parse_bgl_line
    return unparsed_line
