"""VariantConfig: ablatable experiment identity for Phase 2."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sweagent_lab.agents.toolsets import ToolsetProfile
from sweagent_lab.agents.types import ALL_ROLE_NAMES, RoleName
from sweagent_lab.config.models import ModelConfig

TopologyName = Literal["single"]
RoutingMode = Literal["rule"]


def _default_roles_enabled() -> list[RoleName]:
    return ["single"]


class VariantConfig(BaseModel):
    """Hashed identity of a Phase 2 variant.

    P2-M1 adds role enablement, per-role models, toolset profile, and routing.
    ``topology`` remains ``single`` until P2-M2.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    name: str
    topology: TopologyName
    roles_enabled: list[RoleName] = Field(default_factory=_default_roles_enabled)
    role_models: dict[RoleName, ModelConfig] = Field(default_factory=dict)
    toolset_profile: ToolsetProfile = "least_privilege"
    routing_mode: RoutingMode = "rule"
    max_plan_revisions: int = Field(default=2, ge=0)
    max_dev_test_iters: int = Field(default=3, ge=0)
    max_review_rounds: int = Field(default=2, ge=0)

    @field_validator("roles_enabled")
    @classmethod
    def _roles_nonempty_unique(cls, value: list[RoleName]) -> list[RoleName]:
        if not value:
            raise ValueError("roles_enabled must be non-empty")
        if len(value) != len(set(value)):
            raise ValueError("roles_enabled must not contain duplicates")
        unknown = [r for r in value if r not in ALL_ROLE_NAMES]
        if unknown:
            raise ValueError(f"unknown roles: {unknown}")
        return value

    @model_validator(mode="after")
    def _role_models_subset(self) -> VariantConfig:
        enabled = set(self.roles_enabled)
        for role in self.role_models:
            if role not in enabled:
                raise ValueError(
                    f"role_models contains disabled role {role!r}; "
                    "enable it in roles_enabled or remove the override"
                )
        return self


def single_variant(*, name: str = "single") -> VariantConfig:
    """Default single-agent control variant."""
    return VariantConfig(
        schema_version=1,
        name=name,
        topology="single",
        roles_enabled=["single"],
        toolset_profile="least_privilege",
        routing_mode="rule",
    )
