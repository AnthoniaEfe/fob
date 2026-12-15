"""Typed handoffs and role I/O stubs (filled by P2-M5 role agents)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from sweagent_lab.agents.types import RoleName


def _utc_now() -> datetime:
    return datetime.now(UTC)


class PlanSubtask(BaseModel):
    """One planner subtask (schema only until P2-M5)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    description: str
    depends_on: list[str] = Field(default_factory=list)


class PlanPayload(BaseModel):
    """Planner handoff payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    goal: str
    subtasks: list[PlanSubtask] = Field(default_factory=list)


class ContextFinding(BaseModel):
    """One researcher finding with evidence pointer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    summary: str
    evidence: str
    path: str | None = None


class ContextPackPayload(BaseModel):
    """Researcher handoff payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    files: list[str] = Field(default_factory=list)
    symbols: list[str] = Field(default_factory=list)
    findings: list[ContextFinding] = Field(default_factory=list)


class TestReportPayload(BaseModel):
    """Tester handoff payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passed: bool
    summary: str
    failing_tests: list[str] = Field(default_factory=list)


class ReviewIssue(BaseModel):
    """One reviewer issue."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    severity: Literal["low", "medium", "high", "critical"]
    category: Literal["correctness", "bugs", "security", "other"]
    message: str


class ReviewVerdictPayload(BaseModel):
    """Reviewer handoff payload."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    decision: Literal["approve", "reject"]
    issues: list[ReviewIssue] = Field(default_factory=list)
    summary: str = ""


class HandoffMessage(BaseModel):
    """Structured inter-role handoff (summary only; no raw tool transcripts)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    from_role: RoleName
    to_role: RoleName | None
    summary: str
    payload_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utc_now)

    @classmethod
    def from_payload(
        cls,
        *,
        from_role: RoleName,
        to_role: RoleName | None,
        summary: str,
        payload: BaseModel,
    ) -> HandoffMessage:
        dumped = payload.model_dump(mode="json")
        return cls(
            from_role=from_role,
            to_role=to_role,
            summary=summary,
            payload_type=type(payload).__name__,
            payload=dumped if isinstance(dumped, dict) else {"value": dumped},
        )
