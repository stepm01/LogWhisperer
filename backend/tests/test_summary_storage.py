"""US-7-T-2: the OpenSearch cache for checked block summaries."""

from typing import Any

import pytest
from opensearchpy import NotFoundError

from app.ask.summary import SummaryResult, SummarySentence
from app.search.summaries import (
    INDEX_BODY,
    INDEX_NAME,
    read_summary,
    store_summary,
    summary_id,
)

FILE_ID = "file-a"
BLOCK_ID = "blk_-42"
MODEL = "claude-haiku-5-5"


class FakeIndices:
    def __init__(self, exists: bool = False) -> None:
        self.exists_result = exists
        self.exists_calls: list[str] = []
        self.create_calls: list[dict[str, Any]] = []

    def exists(self, index: str) -> bool:
        self.exists_calls.append(index)
        return self.exists_result

    def create(self, **kwargs: Any) -> dict[str, bool]:
        self.create_calls.append(kwargs)
        self.exists_result = True
        return {"acknowledged": True}


class FakeClient:
    def __init__(self, *, index_exists: bool = False) -> None:
        self.indices = FakeIndices(index_exists)
        self.documents: dict[str, dict[str, Any]] = {}
        self.get_calls: list[dict[str, Any]] = []
        self.index_calls: list[dict[str, Any]] = []

    def get(self, **kwargs: Any) -> dict[str, Any]:
        self.get_calls.append(kwargs)
        try:
            return {"_source": self.documents[kwargs["id"]]}
        except KeyError as exc:
            raise NotFoundError(404, "not_found", {}) from exc

    def index(self, **kwargs: Any) -> dict[str, str]:
        self.index_calls.append(kwargs)
        self.documents[kwargs["id"]] = kwargs["body"]
        return {"result": "created"}


def result(status: str = "summarized") -> SummaryResult:
    sentences = (
        [SummarySentence(text="The write failed.", line_nos=[12])]
        if status == "summarized"
        else []
    )
    return SummaryResult(status=status, sentences=sentences, model=MODEL)


@pytest.mark.parametrize("status", ["summarized", "insufficient_evidence"])
def test_US_7_T_2_stores_and_reads_each_status_with_the_agreed_mapping(
    status: str,
) -> None:
    client = FakeClient()
    checked = result(status)

    store_summary(client, FILE_ID, BLOCK_ID, checked)

    assert client.indices.create_calls == [
        {"index": INDEX_NAME, "body": INDEX_BODY}
    ]
    expected_id = f"{FILE_ID}:{BLOCK_ID}:{MODEL}"
    assert client.index_calls == [
        {
            "index": INDEX_NAME,
            "id": expected_id,
            "body": {
                "file_id": FILE_ID,
                "block_id": BLOCK_ID,
                "model": MODEL,
                "status": status,
                "sentences": [sentence.model_dump() for sentence in checked.sentences],
            },
            "refresh": "wait_for",
        }
    ]
    assert read_summary(client, FILE_ID, BLOCK_ID, MODEL) == checked


def test_US_7_T_2_existing_index_is_reused_and_models_have_distinct_keys() -> None:
    client = FakeClient(index_exists=True)

    store_summary(client, FILE_ID, BLOCK_ID, result())

    assert client.indices.create_calls == []
    assert summary_id(FILE_ID, BLOCK_ID, "model-a") != summary_id(
        FILE_ID, BLOCK_ID, "model-b"
    )


def test_US_7_T_2_missing_cache_document_or_index_is_a_cache_miss() -> None:
    client = FakeClient()

    assert read_summary(client, FILE_ID, BLOCK_ID, MODEL) is None


@pytest.mark.parametrize(
    "source",
    [
        {"file_id": "other", "block_id": BLOCK_ID, "model": MODEL},
        {
            "file_id": FILE_ID,
            "block_id": BLOCK_ID,
            "model": MODEL,
            "status": "summarized",
            "sentences": [],
        },
        {
            "file_id": FILE_ID,
            "block_id": BLOCK_ID,
            "model": MODEL,
            "status": "insufficient_evidence",
            "sentences": [{"text": "Should be empty.", "line_nos": [1]}],
        },
    ],
)
def test_US_7_T_2_invalid_cached_documents_are_rejected(source: dict) -> None:
    client = FakeClient(index_exists=True)
    client.documents[summary_id(FILE_ID, BLOCK_ID, MODEL)] = source

    with pytest.raises(RuntimeError, match="cached summary|cache key"):
        read_summary(client, FILE_ID, BLOCK_ID, MODEL)


def test_US_7_T_2_unconfirmed_cache_write_is_an_error() -> None:
    client = FakeClient(index_exists=True)
    client.index = lambda **_kwargs: {"result": "noop"}

    with pytest.raises(RuntimeError, match="did not store"):
        store_summary(client, FILE_ID, BLOCK_ID, result())
