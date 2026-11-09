"""Match HDFS messages to the canonical Loghub E1-E29 event definitions.

Ported from Spike #17. Definitions come from preprocessed/HDFS.log_templates.csv
in https://zenodo.org/records/8196385/files/HDFS_v1.zip (LogPAI/Loghub).
Source CSV SHA-256: 92e5200c9ddd9c38730d1a983c957e2a36b34cf8bd9434a6eba46932b1c3b1d4.
Only the fixed parser definitions are bundled; datasets stay outside Git.
"""

import re
from collections.abc import Iterable

WILDCARD = "[*]"
HDFS_TEMPLATES: tuple[tuple[str, str], ...] = (
    ("E1", "[*]Adding an already existing block[*]"),
    ("E2", "[*]Verification succeeded for[*]"),
    ("E3", "[*]Served block[*]to[*]"),
    ("E4", "[*]Got exception while serving[*]to[*]"),
    ("E5", "[*]Receiving block[*]src:[*]dest:[*]"),
    ("E6", "[*]Received block[*]src:[*]dest:[*]of size[*]"),
    ("E7", "[*]writeBlock[*]received exception[*]"),
    ("E8", "[*]PacketResponder[*]for block[*]Interrupted[*]"),
    ("E9", "[*]Received block[*]of size[*]from[*]"),
    ("E10", "[*]PacketResponder[*]Exception[*]"),
    ("E11", "[*]PacketResponder[*]for block[*]terminating[*]"),
    ("E12", "[*]:Exception writing block[*]to mirror[*]"),
    ("E13", "[*]Receiving empty packet for block[*]"),
    ("E14", "[*]Exception in receiveBlock for block[*]"),
    (
        "E15",
        "[*]Changing block file offset of block[*]from[*]to[*]meta file offset to[*]",
    ),
    ("E16", "[*]:Transmitted block[*]to[*]"),
    ("E17", "[*]:Failed to transfer[*]to[*]got[*]"),
    ("E18", "[*]Starting thread to transfer block[*]to[*]"),
    ("E19", "[*]Reopen Block[*]"),
    (
        "E20",
        "[*]Unexpected error trying to delete block[*]BlockInfo not found in volumeMap[*]",
    ),
    ("E21", "[*]Deleting block[*]file[*]"),
    ("E22", "[*]BLOCK* NameSystem[*]allocateBlock:[*]"),
    ("E23", "[*]BLOCK* NameSystem[*]delete:[*]is added to invalidSet of[*]"),
    (
        "E24",
        "[*]BLOCK* Removing block[*]from neededReplications as it does not belong to any file[*]",
    ),
    ("E25", "[*]BLOCK* ask[*]to replicate[*]to[*]"),
    (
        "E26",
        "[*]BLOCK* NameSystem[*]addStoredBlock: blockMap updated:[*]is added to[*]size[*]",
    ),
    (
        "E27",
        "[*]BLOCK* NameSystem[*]addStoredBlock: Redundant addStoredBlock request received for[*]on[*]size[*]",
    ),
    (
        "E28",
        "[*]BLOCK* NameSystem[*]addStoredBlock: addStoredBlock request received for[*]on[*]size[*]But it does not belong to any file[*]",
    ),
    ("E29", "[*]PendingReplicationMonitor timed out block[*]"),
)


def template_to_pattern(template: str) -> str:
    """Escape literal text and turn each Loghub [*] wildcard into a regex."""
    return ".*?".join(re.escape(part) for part in template.split(WILDCARD))


class EventMatcher:
    """Map complete messages to event IDs, trying more literal templates first.

    Templates default to Loghub's 29 HDFS definitions. Custom definitions are
    useful for tests. Patterns compile once when the matcher is constructed.
    event_ids keeps the spike's lexicographic order for event-count vectors.
    """

    def __init__(self, templates: Iterable[tuple[str, str]] = HDFS_TEMPLATES) -> None:
        ordered = sorted(
            templates, key=lambda item: -len(item[1].replace(WILDCARD, ""))
        )
        self.event_ids = sorted(event_id for event_id, _ in ordered)
        self._group_to_event: dict[str, str] = {}
        alternatives = []
        for index, (event_id, template) in enumerate(ordered):
            group = f"t{index}"
            self._group_to_event[group] = event_id
            alternatives.append(f"(?P<{group}>{template_to_pattern(template)})")
        self._pattern = re.compile("|".join(alternatives))

    def match(self, message: str) -> str | None:
        """Return the first full match's event ID, or None for an unknown message."""
        found = self._pattern.fullmatch(message.strip())
        if found is None or found.lastgroup is None:
            return None
        return self._group_to_event[found.lastgroup]
