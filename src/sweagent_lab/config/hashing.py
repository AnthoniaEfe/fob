"""Canonical SHA-256 identity for an experiment config."""

import hashlib
import json

from sweagent_lab.config.models import ExperimentConfig


def canonical_bytes(cfg: ExperimentConfig) -> bytes:
    """Serialize an experiment config to canonical UTF-8 JSON bytes.

    Mapping keys are sorted. List order is preserved. The serializer is the
    stdlib ``json`` module; do not switch it without bumping ``schema_version``.
    """
    payload = cfg.model_dump(mode="json")
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return raw.encode("utf-8")


def config_hash(cfg: ExperimentConfig) -> str:
    """Return ``sha256:<hex>`` for the validated experiment config.

    Runtime settings, secrets, git SHA, timestamps, and run ids are not inputs.
    """
    digest = hashlib.sha256(canonical_bytes(cfg)).hexdigest()
    return f"sha256:{digest}"
