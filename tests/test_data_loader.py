"""Offline tests for instance parsing, subset selection, and resolve."""

from pathlib import Path

import pytest
import yaml

from sweagent_lab.config.loader import load_experiment, run_config_check
from sweagent_lab.config.models import ExperimentConfig
from sweagent_lab.data.loader import (
    load_instances,
    load_rows_from_json,
    normalize_string_list,
    parse_instance,
    resolve_instances,
)
from sweagent_lab.data.subset import require_frozen_subset, select_instance_ids

FIXTURES = Path(__file__).parent / "fixtures"
INSTANCES = FIXTURES / "instances_min.json"
MIN_CONFIG = FIXTURES / "experiment_min.yaml"


def test_parse_instance_normalizes_json_string_lists() -> None:
    rows = load_rows_from_json(INSTANCES)
    second = parse_instance(rows[1])
    assert second.FAIL_TO_PASS == ["tests/test_gadget.py::test_none"]
    assert second.PASS_TO_PASS == ["tests/test_gadget.py::test_ok"]


def test_normalize_string_list_rejects_bad_shapes() -> None:
    with pytest.raises(ValueError, match="FAIL_TO_PASS"):
        normalize_string_list({"a": 1}, field_name="FAIL_TO_PASS")
    with pytest.raises(ValueError, match="PASS_TO_PASS"):
        normalize_string_list([1, 2], field_name="PASS_TO_PASS")


def test_load_instances_preserves_requested_id_order() -> None:
    rows = load_rows_from_json(INSTANCES)
    loaded = load_instances(
        "swebench_lite",
        ["acme__gadget-2", "acme__widget-1"],
        rows=rows,
    )
    assert [inst.instance_id for inst in loaded] == ["acme__gadget-2", "acme__widget-1"]


def test_load_instances_unknown_id_errors() -> None:
    rows = load_rows_from_json(INSTANCES)
    with pytest.raises(ValueError, match="unknown instance_id"):
        load_instances("swebench_lite", ["missing__id-0"], rows=rows)


def test_select_instance_ids_is_deterministic_and_seed_sensitive() -> None:
    universe = [f"id-{i}" for i in range(20)]
    first = select_instance_ids(universe, seed=7, size=5)
    second = select_instance_ids(universe, seed=7, size=5)
    other = select_instance_ids(universe, seed=8, size=5)
    assert first == second
    assert first != other
    assert len(first) == 5
    assert len(set(first)) == 5


def test_select_instance_ids_sorts_universe_before_sample() -> None:
    shuffled = ["b", "a", "c", "d"]
    reversed_order = ["d", "c", "b", "a"]
    assert select_instance_ids(shuffled, seed=1, size=2) == select_instance_ids(
        reversed_order, seed=1, size=2
    )


def test_select_instance_ids_rejects_oversized_request() -> None:
    with pytest.raises(ValueError, match="exceeds available"):
        select_instance_ids(["a", "b"], seed=0, size=3)


def test_require_frozen_subset_rejects_empty_and_duplicates() -> None:
    cfg = load_experiment(MIN_CONFIG)
    empty = cfg.model_copy(update={"dataset": cfg.dataset.model_copy(update={"instance_ids": []})})
    with pytest.raises(ValueError, match="empty"):
        require_frozen_subset(empty)

    dup = cfg.model_copy(
        update={
            "dataset": cfg.dataset.model_copy(
                update={"instance_ids": ["repo__a-1", "repo__a-1", "repo__b-2"]}
            )
        }
    )
    with pytest.raises(ValueError, match="duplicates"):
        require_frozen_subset(dup)

    require_frozen_subset(cfg)


def test_resolve_instances_uses_config_order() -> None:
    rows = load_rows_from_json(INSTANCES)
    cfg = ExperimentConfig.model_validate(
        {
            "schema_version": 1,
            "name": "fixture-resolve",
            "seed": 0,
            "model": {
                "provider": "openai",
                "model_id": "gpt-test",
                "temperature": 0.0,
                "max_output_tokens": 128,
                "input_usd_per_1m_tokens": 0.15,
                "output_usd_per_1m_tokens": 0.6,
            },
            "prompt_version": "react_v1",
            "dataset": {
                "name": "swebench_lite",
                "subset_seed": 0,
                "instance_ids": ["acme__gadget-2", "acme__widget-1"],
            },
            "budget": {"max_steps": 1, "max_usd": 0.1, "max_wall_seconds": 10},
        }
    )
    resolved = resolve_instances(cfg, rows=rows)
    assert [inst.instance_id for inst in resolved] == ["acme__gadget-2", "acme__widget-1"]


def test_run_config_check_rejects_empty_instance_ids(tmp_path: Path) -> None:
    cfg = load_experiment(MIN_CONFIG)
    empty = cfg.model_copy(update={"dataset": cfg.dataset.model_copy(update={"instance_ids": []})})
    path = tmp_path / "empty_ids.yaml"
    path.write_text(
        yaml.safe_dump(empty.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
    assert run_config_check(path, pending_message="should not print") == 1


def test_experiment_config_still_allows_empty_ids_at_schema_level() -> None:
    cfg = load_experiment(MIN_CONFIG)
    empty = cfg.model_copy(update={"dataset": cfg.dataset.model_copy(update={"instance_ids": []})})
    assert empty.dataset.instance_ids == []


@pytest.mark.network
def test_live_hf_lite_loads_one_known_field() -> None:
    """Optional smoke: needs network. Not selected by default CI."""
    from sweagent_lab.data.loader import load_dataset_rows

    rows = load_dataset_rows("swebench_lite")
    assert len(rows) > 0
    first = parse_instance(rows[0])
    assert first.instance_id
    assert first.repo
    assert first.base_commit
    assert first.problem_statement
