"""Full SWE-bench instances and the leakage-safe agent view."""

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

FORBIDDEN_AGENT_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "patch",
        "test_patch",
        "hints_text",
        "FAIL_TO_PASS",
        "PASS_TO_PASS",
    }
)


class Instance(BaseModel):
    """Full SWE-bench row, including fields the agent must never see."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    instance_id: str
    repo: str
    base_commit: str
    problem_statement: str
    patch: str
    test_patch: str
    hints_text: str
    FAIL_TO_PASS: list[str]
    PASS_TO_PASS: list[str]
    version: str | None = None
    environment_setup_commit: str | None = None
    created_at: str | None = None


class AgentTask(BaseModel):
    """Agent-visible view of an instance.

    Includes ``instance_id`` for tracing. Gold patch, tests, and hints are
    intentionally absent; see ``FORBIDDEN_AGENT_FIELDS``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    instance_id: str
    repo: str
    base_commit: str
    problem_statement: str = Field(description="Issue title and body only.")


def to_agent_task(instance: Instance) -> AgentTask:
    """Project a full instance to the agent-visible view.

    This is the sole conversion path from ``Instance`` to ``AgentTask``.
    """
    return AgentTask(
        instance_id=instance.instance_id,
        repo=instance.repo,
        base_commit=instance.base_commit,
        problem_statement=instance.problem_statement,
    )
