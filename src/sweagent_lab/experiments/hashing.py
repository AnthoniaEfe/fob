"""Canonical hash for VariantConfig."""

from __future__ import annotations

import hashlib
import json

from sweagent_lab.experiments.variant import VariantConfig


def variant_canonical_bytes(cfg: VariantConfig) -> bytes:
    """Serialize a variant config to canonical UTF-8 JSON bytes."""
    payload = cfg.model_dump(mode="json")
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return raw.encode("utf-8")


def variant_config_hash(cfg: VariantConfig) -> str:
    """Return ``sha256:<hex>`` for the validated variant config."""
    digest = hashlib.sha256(variant_canonical_bytes(cfg)).hexdigest()
    return f"sha256:{digest}"
