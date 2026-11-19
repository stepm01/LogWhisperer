"""The lookup-rule model and how its file is loaded; no OpenSearch or real model needed."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.anomaly import (
    AnomalyModelUnavailableError,
    BlockScore,
    LookupRuleModel,
    get_anomaly_model,
)
from app.anomaly import (
    model as model_module,
)
from app.parsing import EventMatcher

EVENT_IDS = EventMatcher().event_ids  # E1, E10, E11, ... in the parser's column order


def vector(**counts: int) -> tuple[int, ...]:
    """A count vector over every event; ``vector(E5=1, E11=1)``."""
    return tuple(counts.get(event_id, 0) for event_id in EVENT_IDS)


def write_model_file(path: Path, **overrides: object) -> Path:
    data = {
        "type": "lookup-rule",
        "name": "lookup-rule-test",
        "event_ids": EVENT_IDS,
        "normal_vectors": [vector(E5=1, E11=1), vector(E5=1, E6=1, E11=1)],
    } | overrides
    path.write_text(json.dumps(data))
    return path


@pytest.fixture(autouse=True)
def fresh_model_cache() -> Iterator[None]:
    model_module._load_model.cache_clear()
    yield
    model_module._load_model.cache_clear()


def test_a_block_seen_in_normal_training_is_not_flagged() -> None:
    model = LookupRuleModel("m", EVENT_IDS, {vector(E5=1, E11=1)})

    assert model.score([["E5", "E11"]]) == [BlockScore(0.0, False)]


def test_a_block_never_seen_in_normal_training_is_flagged() -> None:
    model = LookupRuleModel("m", EVENT_IDS, {vector(E5=1, E11=1)})

    assert model.score([["E5", "E5", "E11"]]) == [BlockScore(1.0, True)]


def test_only_event_counts_matter_not_their_order() -> None:
    model = LookupRuleModel("m", EVENT_IDS, {vector(E5=1, E11=1)})

    assert model.score([["E11", "E5"]]) == [BlockScore(0.0, False)]


def test_a_block_with_no_events_has_nothing_to_judge() -> None:
    model = LookupRuleModel("m", EVENT_IDS, {vector(E5=1)})

    assert model.score([[]]) == [BlockScore(0.0, False)]


def test_unknown_event_ids_are_ignored() -> None:
    model = LookupRuleModel("m", EVENT_IDS, {vector(E5=1)})

    assert model.score([["E5", "E999"]]) == [BlockScore(0.0, False)]


def test_scores_come_back_one_per_block_in_order() -> None:
    model = LookupRuleModel("m", EVENT_IDS, {vector(E5=1)})

    scores = model.score([["E5"], ["E6"], ["E5"]])

    assert [s.flagged for s in scores] == [False, True, False]


def test_load_reads_name_and_normal_vectors(tmp_path: Path) -> None:
    path = write_model_file(tmp_path / "model.json")

    model = LookupRuleModel.load(path)

    assert model.name == "lookup-rule-test"
    assert model.score([["E5", "E11"]]) == [BlockScore(0.0, False)]
    assert model.score([["E6"]]) == [BlockScore(1.0, True)]


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "isolation-forest"},
        {"event_ids": ["E1", "E2"], "normal_vectors": [[1, 1]]},
        {"normal_vectors": [[1, 2, 3]]},
        {"name": None, "event_ids": None},
    ],
)
def test_load_rejects_a_file_that_does_not_fit_the_parser(
    tmp_path: Path, overrides: dict[str, object]
) -> None:
    path = write_model_file(tmp_path / "model.json", **overrides)

    with pytest.raises(AnomalyModelUnavailableError):
        LookupRuleModel.load(path)


def test_load_rejects_a_missing_file_and_invalid_json(tmp_path: Path) -> None:
    with pytest.raises(AnomalyModelUnavailableError):
        LookupRuleModel.load(tmp_path / "missing.json")

    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    with pytest.raises(AnomalyModelUnavailableError):
        LookupRuleModel.load(broken)


def test_get_anomaly_model_uses_model_path_and_loads_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = write_model_file(tmp_path / "model.json")
    monkeypatch.setenv("MODEL_PATH", str(path))

    first = get_anomaly_model()
    path.unlink()  # a cached model keeps working without the file

    assert get_anomaly_model() is first
    assert first.name == "lookup-rule-test"


def test_a_failed_load_is_not_cached_so_adding_the_file_fixes_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "model.json"
    monkeypatch.setenv("MODEL_PATH", str(path))

    with pytest.raises(AnomalyModelUnavailableError):
        get_anomaly_model()

    write_model_file(path)
    assert get_anomaly_model().name == "lookup-rule-test"


def test_a_relative_model_path_is_read_from_the_repo_root_not_the_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "repo"
    (root / "models").mkdir(parents=True)
    write_model_file(root / "models" / "baseline_lookup.json")
    backend = root / "backend"  # where the README starts Uvicorn
    backend.mkdir()
    monkeypatch.setattr(model_module, "REPO_ROOT", root)
    monkeypatch.delenv("MODEL_PATH", raising=False)  # the default is a relative path
    monkeypatch.chdir(backend)

    assert get_anomaly_model().name == "lookup-rule-test"
