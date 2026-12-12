"""Config hash stability and the M0 eval/report seams."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from sweagent_lab.config.hashing import canonical_bytes, config_hash
from sweagent_lab.config.loader import load_experiment, run_config_check
from sweagent_lab.config.models import ExperimentConfig

FIXTURES = Path(__file__).parent / "fixtures"
MIN_CONFIG = FIXTURES / "experiment_min.yaml"
REORDERED_CONFIG = FIXTURES / "experiment_reordered.yaml"

# Pinned under CPython's stdlib json. Bump schema_version if this changes.
GOLDEN_HASH = "sha256:9a60891458166ac7cc7168ca13e613e6a536dcd1816d5bb9d0e9b6fa311ff0a4"


def test_reordered_keys_and_comments_hash_identically() -> None:
    original = load_experiment(MIN_CONFIG)
    reordered = load_experiment(REORDERED_CONFIG)
    assert config_hash(original) == config_hash(reordered)


def test_seed_or_model_id_change_changes_hash() -> None:
    cfg = load_experiment(MIN_CONFIG)
    changed_seed = cfg.model_copy(update={"seed": cfg.seed + 1})
    changed_model = cfg.model_copy(
        update={"model": cfg.model.model_copy(update={"model_id": "other-model"})}
    )
    assert config_hash(changed_seed) != config_hash(cfg)
    assert config_hash(changed_model) != config_hash(cfg)


def test_instance_id_order_is_significant() -> None:
    cfg = load_experiment(MIN_CONFIG)
    flipped_ids = list(reversed(cfg.dataset.instance_ids))
    flipped = cfg.model_copy(
        update={"dataset": cfg.dataset.model_copy(update={"instance_ids": flipped_ids})}
    )
    assert flipped_ids != cfg.dataset.instance_ids
    assert config_hash(flipped) != config_hash(cfg)


def test_runtime_key_is_rejected() -> None:
    raw = yaml_mapping(MIN_CONFIG)
    raw["database_url"] = "postgresql+psycopg://sweagent:sweagent@localhost/sweagent_lab"
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate(raw)


def test_empty_instance_ids_validate() -> None:
    cfg = load_experiment(MIN_CONFIG)
    empty = cfg.model_copy(update={"dataset": cfg.dataset.model_copy(update={"instance_ids": []})})
    assert empty.dataset.instance_ids == []
    assert config_hash(empty) != config_hash(cfg)


def test_canonical_json_omits_runtime_fields() -> None:
    payload = json.loads(canonical_bytes(load_experiment(MIN_CONFIG)))
    assert "database_url" not in payload
    assert "openai_api_key" not in payload
    assert payload["dataset"]["instance_ids"] == ["repo__a-1", "repo__b-2"]


def test_golden_hash_is_pinned() -> None:
    assert config_hash(load_experiment(MIN_CONFIG)) == GOLDEN_HASH


def test_missing_field_is_rejected(tmp_path: Path) -> None:
    raw = yaml_mapping(MIN_CONFIG)
    del raw["seed"]
    path = tmp_path / "missing.yaml"
    path.write_text(_dump(raw), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_experiment(path)


@pytest.mark.parametrize(
    ("module", "marker"),
    [
        ("sweagent_lab.eval", "Evaluation execution starts in M7. No run was started."),
        ("sweagent_lab.analysis", "Report generation starts in M9. No report was written."),
    ],
)
def test_cli_prints_hash_and_writes_nothing(tmp_path: Path, module: str, marker: str) -> None:
    expected = config_hash(load_experiment(MIN_CONFIG))
    result = subprocess.run(
        [sys.executable, "-m", module, "--config", str(MIN_CONFIG.resolve())],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert expected in result.stdout
    assert marker in result.stdout
    assert list(tmp_path.iterdir()) == []


def test_cli_rejects_invalid_config(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("schema_version: 1\nname: incomplete\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "sweagent_lab.eval", "--config", str(path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert list(tmp_path.iterdir()) == [path]


def test_run_config_check_rejects_empty_instance_ids(tmp_path: Path) -> None:
    cfg = load_experiment(MIN_CONFIG)
    empty = cfg.model_copy(update={"dataset": cfg.dataset.model_copy(update={"instance_ids": []})})
    path = tmp_path / "empty_ids.yaml"
    path.write_text(_dump(empty.model_dump(mode="json")), encoding="utf-8")
    assert run_config_check(path, pending_message="should not appear") == 1


def yaml_mapping(path: Path) -> dict[str, object]:
    loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise AssertionError("fixture must be a mapping")
    mapping: dict[str, object] = {}
    for key, value in loaded.items():
        if not isinstance(key, str):
            raise AssertionError("fixture keys must be strings")
        mapping[key] = value
    return mapping


def _dump(payload: dict[str, object]) -> str:
    dumped: object = yaml.safe_dump(payload, sort_keys=False)
    if not isinstance(dumped, str):
        raise AssertionError("yaml dump must be a string")
    return dumped
