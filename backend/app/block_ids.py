"""Validation and construction of HDFS and BGL scored-unit identifiers."""

import re

HDFS_BLOCK_ID_SOURCE = r"blk_-?\d+"
BGL_NODE_SOURCE = r"[A-Z0-9][A-Z0-9:_-]{0,63}"
BGL_UNIT_ID_SOURCE = rf"bgl_node_{BGL_NODE_SOURCE}"

HDFS_BLOCK_ID_PATTERN = re.compile(HDFS_BLOCK_ID_SOURCE)
BGL_NODE_PATTERN = re.compile(BGL_NODE_SOURCE)
BLOCK_ID_PATTERN = re.compile(rf"(?:{HDFS_BLOCK_ID_SOURCE}|{BGL_UNIT_ID_SOURCE})")
BLOCK_ID_ERROR = "block_id must be an HDFS block or BGL node ID."


def bgl_unit_id(node: str) -> str:
    """Return the stored unit ID for one validated BGL node value."""
    if not BGL_NODE_PATTERN.fullmatch(node):
        raise ValueError("Invalid BGL node ID.")
    return f"bgl_node_{node}"


def check_block_id(block_id: str) -> None:
    """Accept an HDFS block ID or the agreed BGL per-node unit ID."""
    if not BLOCK_ID_PATTERN.fullmatch(block_id):
        raise ValueError(BLOCK_ID_ERROR)
