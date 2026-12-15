"""VariantConfig schema and hash stability."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from sweagent_lab.experiments.hashing import variant_config_hash
from sweagent_lab.experiments.loader import load_variant
from sweagent_lab.experiments.variant import VariantConfig, single_variant


def test_load_single_yaml() -> None:
    cfg = load_variant(Path("configs/variants/single.yaml"))
    assert cfg.topology == "single"
    assert cfg.name == "single"
    assert cfg.schema_version == 1
    assert cfg.roles_enabled == ["single"]
    assert cfg.routing_mode == "rule"
    assert cfg.toolset_profile == "least_privilege"


def test_variant_hash_stable() -> None:
    a = single_variant()
    b = VariantConfig(schema_version=1, name="single", topology="single")
    assert variant_config_hash(a) == variant_config_hash(b)
    assert variant_config_hash(a).startswith("sha256:")


def test_unknown_topology_rejected() -> None:
    with pytest.raises(ValidationError):
        VariantConfig.model_validate({"schema_version": 1, "name": "x", "topology": "multi5"})


def test_extra_fields_rejected() -> None:
    with pytest.raises(ValidationError):
        VariantConfig.model_validate(
            {"schema_version": 1, "name": "x", "topology": "single", "extra": 1}
        )


def test_role_models_must_be_enabled() -> None:
    from sweagent_lab.config.models import ModelConfig

    model = ModelConfig(
        provider="openai",
        model_id="m",
        temperature=0.0,
        max_output_tokens=1,
        input_usd_per_1m_tokens=1.0,
        output_usd_per_1m_tokens=1.0,
    )
    with pytest.raises(ValidationError):
        VariantConfig(
            schema_version=1,
            name="x",
            topology="single",
            roles_enabled=["planner"],
            role_models={"reviewer": model},
        )


def test_llm_router_rejected_until_later_milestone() -> None:
    with pytest.raises(ValidationError):
        VariantConfig.model_validate(
            {
                "schema_version": 1,
                "name": "x",
                "topology": "single",
                "routing_mode": "llm_router",
            }
        )
