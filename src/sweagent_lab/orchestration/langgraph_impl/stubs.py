"""Scripted Role stubs for LangGraph path tests (not production P2-M5 agents)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from sweagent_lab.agents.protocol import RoleContext, RoleOutcome
from sweagent_lab.agents.schemas import (
    ContextPackPayload,
    HandoffMessage,
    PlanPayload,
    ReviewVerdictPayload,
    TestReportPayload,
)
from sweagent_lab.agents.types import RoleName
from sweagent_lab.llm.budgeted import BudgetedLLMClient, BudgetExhaustedError
from sweagent_lab.llm.types import ChatMessage, LLMResponse, TokenUsage
from sweagent_lab.orchestration.state import InstanceState

StubFn = Callable[[RoleContext, int], RoleOutcome]


def _cheap_response() -> LLMResponse:
    return LLMResponse(
        message=ChatMessage(role="assistant", content="ok"),
        usage=TokenUsage(input_tokens=5, output_tokens=2),
        cost_usd=0.01,
        latency_ms=1.0,
    )


class ScriptedRole:
    """Role that runs a scripted function per invocation count."""

    def __init__(
        self,
        role: RoleName,
        script: Sequence[StubFn] | StubFn,
        *,
        llm: BudgetedLLMClient | None = None,
        charge_llm: bool = False,
    ) -> None:
        self._name = role
        self._script: list[StubFn] = [script] if callable(script) else list(script)
        self._calls = 0
        self._llm = llm
        self._charge_llm = charge_llm

    @property
    def name(self) -> RoleName:
        return self._name

    def run(self, ctx: RoleContext) -> RoleOutcome:
        idx = min(self._calls, len(self._script) - 1)
        self._calls += 1
        if self._charge_llm and self._llm is not None:
            self._llm.with_role(self._name).complete(
                [ChatMessage(role="user", content=f"{self._name}:{self._calls}")]
            )
        return self._script[idx](ctx, self._calls)


def apply_plan(ctx: RoleContext, _n: int) -> RoleOutcome:
    plan = PlanPayload(goal="fix issue", subtasks=[])
    ctx.state.plan = plan
    msg = HandoffMessage.from_payload(
        from_role="planner",
        to_role="researcher",
        summary="plan",
        payload=plan,
    )
    ctx.state.append_handoff(msg)
    return RoleOutcome(handoff=msg, llm_calls=1, cost_usd=0.0)


def apply_research(ctx: RoleContext, _n: int) -> RoleOutcome:
    pack = ContextPackPayload(files=["a.py"], symbols=["foo"], findings=[])
    ctx.state.context_pack = pack
    msg = HandoffMessage.from_payload(
        from_role="researcher",
        to_role="developer",
        summary="context",
        payload=pack,
    )
    ctx.state.append_handoff(msg)
    return RoleOutcome(handoff=msg, llm_calls=1, cost_usd=0.0)


def apply_develop(ctx: RoleContext, n: int) -> RoleOutcome:
    ctx.state.patch = f"diff --git a/f b/f\n+# patch v{n}\n"
    # Clear prior test/review so loops can re-evaluate.
    ctx.state.test_report = None
    ctx.state.review_verdict = None
    msg = HandoffMessage.from_payload(
        from_role="developer",
        to_role="tester",
        summary="patch",
        payload=PlanPayload(goal=f"patch-{n}"),
    )
    ctx.state.append_handoff(msg)
    return RoleOutcome(handoff=msg, llm_calls=1, cost_usd=0.0)


def apply_test_pass(ctx: RoleContext, _n: int) -> RoleOutcome:
    report = TestReportPayload(passed=True, summary="ok", failing_tests=[])
    ctx.state.test_report = report
    msg = HandoffMessage.from_payload(
        from_role="tester",
        to_role="reviewer",
        summary="tests passed",
        payload=report,
    )
    ctx.state.append_handoff(msg)
    return RoleOutcome(handoff=msg, llm_calls=1, cost_usd=0.0)


def apply_test_fail(ctx: RoleContext, _n: int) -> RoleOutcome:
    report = TestReportPayload(passed=False, summary="fail", failing_tests=["t1"])
    ctx.state.test_report = report
    msg = HandoffMessage.from_payload(
        from_role="tester",
        to_role="developer",
        summary="tests failed",
        payload=report,
    )
    ctx.state.append_handoff(msg)
    return RoleOutcome(handoff=msg, llm_calls=1, cost_usd=0.0)


def apply_review_approve(ctx: RoleContext, _n: int) -> RoleOutcome:
    verdict = ReviewVerdictPayload(decision="approve", summary="lgtm")
    ctx.state.review_verdict = verdict
    msg = HandoffMessage.from_payload(
        from_role="reviewer",
        to_role=None,
        summary="approve",
        payload=verdict,
    )
    ctx.state.append_handoff(msg)
    return RoleOutcome(handoff=msg, llm_calls=1, cost_usd=0.0)


def apply_review_reject(ctx: RoleContext, _n: int) -> RoleOutcome:
    verdict = ReviewVerdictPayload(decision="reject", summary="needs work")
    ctx.state.review_verdict = verdict
    msg = HandoffMessage.from_payload(
        from_role="reviewer",
        to_role="developer",
        summary="reject",
        payload=verdict,
    )
    ctx.state.append_handoff(msg)
    return RoleOutcome(handoff=msg, llm_calls=1, cost_usd=0.0)


def success_roles(
    *,
    llm: BudgetedLLMClient | None = None,
    charge_llm: bool = False,
) -> dict[RoleName, ScriptedRole]:
    """multi5 happy path: all roles succeed on first try."""
    return {
        "planner": ScriptedRole("planner", apply_plan, llm=llm, charge_llm=charge_llm),
        "researcher": ScriptedRole("researcher", apply_research, llm=llm, charge_llm=charge_llm),
        "developer": ScriptedRole("developer", apply_develop, llm=llm, charge_llm=charge_llm),
        "tester": ScriptedRole("tester", apply_test_pass, llm=llm, charge_llm=charge_llm),
        "reviewer": ScriptedRole("reviewer", apply_review_approve, llm=llm, charge_llm=charge_llm),
    }


def fail_then_pass_roles() -> dict[RoleName, ScriptedRole]:
    """Tester fails once then passes; Developer runs twice."""
    return {
        "planner": ScriptedRole("planner", apply_plan),
        "researcher": ScriptedRole("researcher", apply_research),
        "developer": ScriptedRole("developer", apply_develop),
        "tester": ScriptedRole("tester", [apply_test_fail, apply_test_pass]),
        "reviewer": ScriptedRole("reviewer", apply_review_approve),
    }


def review_reject_then_approve_roles() -> dict[RoleName, ScriptedRole]:
    return {
        "planner": ScriptedRole("planner", apply_plan),
        "researcher": ScriptedRole("researcher", apply_research),
        "developer": ScriptedRole("developer", apply_develop),
        "tester": ScriptedRole("tester", apply_test_pass),
        "reviewer": ScriptedRole("reviewer", [apply_review_reject, apply_review_approve]),
    }


def always_fail_tests_roles() -> dict[RoleName, ScriptedRole]:
    return {
        "planner": ScriptedRole("planner", apply_plan),
        "researcher": ScriptedRole("researcher", apply_research),
        "developer": ScriptedRole("developer", apply_develop),
        "tester": ScriptedRole("tester", apply_test_fail),
        "reviewer": ScriptedRole("reviewer", apply_review_approve),
    }


def always_reject_review_roles() -> dict[RoleName, ScriptedRole]:
    return {
        "planner": ScriptedRole("planner", apply_plan),
        "researcher": ScriptedRole("researcher", apply_research),
        "developer": ScriptedRole("developer", apply_develop),
        "tester": ScriptedRole("tester", apply_test_pass),
        "reviewer": ScriptedRole("reviewer", apply_review_reject),
    }


def load_blackboard(data: dict[str, object]) -> InstanceState:
    return InstanceState.model_validate(data)


__all__ = [
    "BudgetExhaustedError",
    "ScriptedRole",
    "_cheap_response",
    "always_fail_tests_roles",
    "always_reject_review_roles",
    "apply_develop",
    "apply_plan",
    "apply_research",
    "apply_review_approve",
    "apply_review_reject",
    "apply_test_fail",
    "apply_test_pass",
    "fail_then_pass_roles",
    "load_blackboard",
    "review_reject_then_approve_roles",
    "success_roles",
]
