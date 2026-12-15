"""Shared per-instance budget ledger charged across all roles."""

from __future__ import annotations

from dataclasses import dataclass, field

from sweagent_lab.config.models import BudgetConfig


@dataclass
class SharedBudget:
    """Mutable consumption tracker over a frozen ``BudgetConfig`` ceiling.

    Mid-run charges via ``charge_usd`` / ``charge_step`` / ``charge_tokens`` refuse
    when a call would exceed the shared ceiling; ``exhausted_reason`` records why.
    """

    max_steps: int
    max_usd: float
    max_wall_seconds: float
    steps_used: int = 0
    usd_used: float = 0.0
    wall_seconds_used: float = 0.0
    tokens_used: int = 0
    _refused: str | None = field(default=None, repr=False)

    @classmethod
    def from_budget_config(cls, cfg: BudgetConfig) -> SharedBudget:
        """Build a ledger from a Phase 1 budget config."""
        return cls(
            max_steps=cfg.max_steps,
            max_usd=cfg.max_usd,
            max_wall_seconds=float(cfg.max_wall_seconds),
        )

    def to_budget_config(self) -> BudgetConfig:
        """Return the original ceilings as a frozen ``BudgetConfig``."""
        return BudgetConfig(
            max_steps=self.max_steps,
            max_usd=self.max_usd,
            max_wall_seconds=int(self.max_wall_seconds),
        )

    def remaining_usd(self) -> float:
        return max(0.0, self.max_usd - self.usd_used)

    def remaining_steps(self) -> int:
        return max(0, self.max_steps - self.steps_used)

    def would_exceed_usd(self, cost: float) -> bool:
        return self.usd_used + cost > self.max_usd + 1e-12

    def charge_usd(self, cost: float) -> bool:
        """Charge USD; return False and set refused reason if over budget."""
        if cost < 0:
            raise ValueError("cost must be non-negative")
        if self._refused is not None:
            return False
        if self.would_exceed_usd(cost):
            self._refused = "max_cost"
            return False
        self.usd_used += cost
        return True

    def charge_step(self, n: int = 1) -> bool:
        """Charge steps; return False if over budget."""
        if n < 0:
            raise ValueError("steps must be non-negative")
        if self._refused is not None:
            return False
        if self.steps_used + n > self.max_steps:
            self._refused = "max_steps"
            return False
        self.steps_used += n
        return True

    def charge_tokens(self, n: int) -> None:
        """Accumulate tokens used (accounting only; no ceiling in BudgetConfig)."""
        if n < 0:
            raise ValueError("tokens must be non-negative")
        self.tokens_used += n

    def record_usage(self, *, steps: int, cost_usd: float, wall_seconds: float) -> None:
        """Replace ledger with observed agent totals (single-agent sync)."""
        self.steps_used = steps
        self.usd_used = cost_usd
        self.wall_seconds_used = wall_seconds

    def exhausted_reason(self) -> str | None:
        """Return termination-style reason if a charge was refused, else None."""
        if self._refused is not None:
            return self._refused
        if self.steps_used >= self.max_steps:
            return "max_steps"
        if self.usd_used >= self.max_usd:
            return "max_cost"
        if self.wall_seconds_used >= self.max_wall_seconds:
            return "max_wall_time"
        return None
