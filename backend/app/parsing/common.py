"""Fallback representation shared by the supported log parsers."""

from app.models import ParsedLine


def unparsed_line(line: str, line_no: int) -> ParsedLine:
    """Preserve one physical line when it does not match the selected format."""
    return ParsedLine(
        line_no=line_no,
        timestamp=None,
        pid=None,
        level=None,
        component=None,
        message=None,
        raw=line.rstrip("\r\n"),
        parsed=False,
        block_ids=[],
    )
