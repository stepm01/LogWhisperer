"""Match BGL messages to stable B1-B120 IDs using the canonical catalog."""

from app.parsing.bgl_templates import BGL_TEMPLATES
from app.parsing.events import WILDCARD, EventMatcher


class BglEventMatcher(EventMatcher):
    """Compile BGL's templates once; use the existing literal-first matcher.

    Loghub uses <*> for BGL parameters. Adapt that syntax without changing
    literal text or HDFS's [*] definitions. event_ids is lexicographically
    ordered, like HDFS's event-vector columns, but uses a disjoint namespace.
    """

    def __init__(self) -> None:
        super().__init__(
            (event_id, template.replace("<*>", WILDCARD))
            for event_id, template in BGL_TEMPLATES
        )
