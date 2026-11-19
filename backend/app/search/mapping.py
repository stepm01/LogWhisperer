"""The logs index mapping agreed in AGENTS.md."""

INDEX_NAME = "logs"
INDEX_BODY = {
    "mappings": {
        "properties": {
            "file_id": {"type": "keyword"},
            "line_no": {"type": "integer"},
            "timestamp": {"type": "date"},
            "pid": {"type": "integer"},
            "level": {"type": "keyword"},
            "component": {"type": "keyword"},
            "message": {"type": "text"},
            "raw": {"type": "text"},
            "parsed": {"type": "boolean"},
            "block_ids": {"type": "keyword"},
            "event_id": {"type": "keyword"},
        }
    }
}
