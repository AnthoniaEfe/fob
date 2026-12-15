"""LLMClient wrapper that charges SharedBudget and tracks per-role usage."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from sweagent_lab.llm.protocol import LLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse
from sweagent_lab.orchestration.budget import SharedBudget


class BudgetExhaustedError(RuntimeError):
    """Raised when an LLM call would exceed the shared instance budget."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"shared budget exhausted: {reason}")
        self.reason = reason


@dataclass
class RoleUsageLedger:
    """In-memory per-role usage for one orchestrator run."""

    by_role: dict[str, dict[str, float | int]] = field(default_factory=dict)

    def add(self, role: str, *, cost_usd: float, input_tokens: int, output_tokens: int) -> None:
        bucket = self.by_role.setdefault(
            role,
            {"llm_calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0},
        )
        bucket["llm_calls"] = int(bucket["llm_calls"]) + 1
        bucket["input_tokens"] = int(bucket["input_tokens"]) + input_tokens
        bucket["output_tokens"] = int(bucket["output_tokens"]) + output_tokens
        bucket["cost_usd"] = float(bucket["cost_usd"]) + cost_usd


class BudgetedLLMClient:
    """Wraps an ``LLMClient``, charging ``SharedBudget`` after each completion.

    Pre-check uses a conservative step charge before the call; USD is charged
    after the response. If USD would exceed the ceiling, the cost is not applied
    and ``BudgetExhaustedError`` is raised (call already happened — recorded as
    data via the exception; orchestrators should terminate).
    """

    def __init__(
        self,
        inner: LLMClient,
        budget: SharedBudget,
        *,
        agent_role: str = "single",
        usage: RoleUsageLedger | None = None,
    ) -> None:
        self._inner = inner
        self._budget = budget
        self._agent_role = str(agent_role)
        self.usage = usage if usage is not None else RoleUsageLedger()

    @property
    def agent_role(self) -> str:
        return self._agent_role

    def with_role(self, role: str) -> BudgetedLLMClient:
        """Return a view that attributes subsequent calls to ``role``."""
        return BudgetedLLMClient(
            self._inner,
            self._budget,
            agent_role=role,
            usage=self.usage,
        )

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        tools: list[dict[str, object]] | None = None,
        tool_choice: str | dict[str, object] | None = None,
    ) -> LLMResponse:
        if not self._budget.charge_step(1):
            reason = self._budget.exhausted_reason() or "max_steps"
            raise BudgetExhaustedError(reason)
        response = self._inner.complete(messages, tools=tools, tool_choice=tool_choice)
        if not self._budget.charge_usd(response.cost_usd):
            reason = self._budget.exhausted_reason() or "max_cost"
            raise BudgetExhaustedError(reason)
        tokens = response.usage.input_tokens + response.usage.output_tokens
        self._budget.charge_tokens(tokens)
        self.usage.add(
            self._agent_role,
            cost_usd=response.cost_usd,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        return response
