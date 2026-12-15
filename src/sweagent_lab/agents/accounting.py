"""Per-role token/cost rollups from reconstructed traces."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RoleUsage(BaseModel):
    """Aggregated LLM usage for one agent role."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_role: str
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class RoleAccountingReport(BaseModel):
    """Per-role accounting for one run instance (or whole run)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    by_role: dict[str, RoleUsage] = Field(default_factory=dict)
    total_cost_usd: float = 0.0
    total_llm_calls: int = 0


def accounting_from_llm_calls(llm_calls: list[dict[str, Any]]) -> RoleAccountingReport:
    """Roll up ``reconstruct`` llm_call detail rows by ``agent_role``."""
    buckets: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {
            "llm_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
        }
    )
    for row in llm_calls:
        role = str(row.get("agent_role") or "single")
        b = buckets[role]
        b["llm_calls"] = int(b["llm_calls"]) + 1
        b["input_tokens"] = int(b["input_tokens"]) + int(row.get("input_tokens") or 0)
        b["output_tokens"] = int(b["output_tokens"]) + int(row.get("output_tokens") or 0)
        b["cost_usd"] = float(b["cost_usd"]) + float(row.get("cost_usd") or 0.0)

    by_role: dict[str, RoleUsage] = {}
    total_cost = 0.0
    total_calls = 0
    for role, b in sorted(buckets.items()):
        usage = RoleUsage(
            agent_role=role,
            llm_calls=int(b["llm_calls"]),
            input_tokens=int(b["input_tokens"]),
            output_tokens=int(b["output_tokens"]),
            cost_usd=float(b["cost_usd"]),
        )
        by_role[role] = usage
        total_cost += usage.cost_usd
        total_calls += usage.llm_calls
    return RoleAccountingReport(
        by_role=by_role,
        total_cost_usd=total_cost,
        total_llm_calls=total_calls,
    )


def accounting_from_instance(inst: dict[str, Any]) -> RoleAccountingReport:
    """Roll up one reconstructed instance dict (``llm_calls_detail`` rows)."""
    raw = inst.get("llm_calls_detail") or inst.get("llm_calls") or []
    rows = [dict(r) for r in raw] if isinstance(raw, list) else []
    return accounting_from_llm_calls(rows)
