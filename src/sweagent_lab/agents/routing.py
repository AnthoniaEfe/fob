"""Per-role model resolution from VariantConfig overrides."""

from __future__ import annotations

from sweagent_lab.agents.types import RoleName
from sweagent_lab.config.models import ModelConfig
from sweagent_lab.experiments.variant import VariantConfig


def resolve_role_model(
    variant: VariantConfig,
    role: RoleName,
    experiment_model: ModelConfig,
) -> ModelConfig:
    """Return the model for ``role`` (variant override or experiment default)."""
    if role not in variant.roles_enabled:
        raise ValueError(f"role {role!r} is disabled in variant {variant.name!r}")
    override = variant.role_models.get(role)
    if override is not None:
        return override
    return experiment_model
