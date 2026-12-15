"""SQLAlchemy ORM models for runs and traces."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON


def _uuid() -> str:
    return str(uuid4())


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class Run(Base):
    """One experiment execution (possibly many instances)."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    config_hash: Mapped[str] = mapped_column(String(80), nullable=False)
    experiment_name: Mapped[str] = mapped_column(String(256), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(256), nullable=False)
    seed: Mapped[int] = mapped_column(Integer, nullable=False)
    git_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    variant_config_hash: Mapped[str | None] = mapped_column(String(80), nullable=True)

    instances: Mapped[list[RunInstance]] = relationship(back_populates="run")


class RunInstance(Base):
    """One instance execution within a run."""

    __tablename__ = "run_instances"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), nullable=False, index=True)
    instance_id: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    termination_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    patch: Mapped[str | None] = mapped_column(Text, nullable=True)
    steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    llm_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    wall_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    run: Mapped[Run] = relationship(back_populates="instances")
    steps_rows: Mapped[list[Step]] = relationship(back_populates="run_instance")
    llm_calls_rows: Mapped[list[LLMCall]] = relationship(back_populates="run_instance")
    tool_calls_rows: Mapped[list[ToolCall]] = relationship(back_populates="run_instance")
    eval_result: Mapped[EvalResult | None] = relationship(
        back_populates="run_instance", uselist=False
    )


class Step(Base):
    """Ordered agent step (llm / tool / system)."""

    __tablename__ = "steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_instance_id: Mapped[str] = mapped_column(
        ForeignKey("run_instances.id"), nullable=False, index=True
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    agent_role: Mapped[str] = mapped_column(String(64), nullable=False, default="single")
    graph_node: Mapped[str] = mapped_column(String(64), nullable=False, default="single_agent")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    run_instance: Mapped[RunInstance] = relationship(back_populates="steps_rows")


class LLMCall(Base):
    """One LLM completion within an instance."""

    __tablename__ = "llm_calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_instance_id: Mapped[str] = mapped_column(
        ForeignKey("run_instances.id"), nullable=False, index=True
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    cached: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    finish_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    messages: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    response: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    agent_role: Mapped[str] = mapped_column(String(64), nullable=False, default="single")
    graph_node: Mapped[str] = mapped_column(String(64), nullable=False, default="single_agent")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    run_instance: Mapped[RunInstance] = relationship(back_populates="llm_calls_rows")


class ToolCall(Base):
    """One tool invocation within an instance."""

    __tablename__ = "tool_calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_instance_id: Mapped[str] = mapped_column(
        ForeignKey("run_instances.id"), nullable=False, index=True
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    arguments: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ok: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_role: Mapped[str] = mapped_column(String(64), nullable=False, default="single")
    graph_node: Mapped[str] = mapped_column(String(64), nullable=False, default="single_agent")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    run_instance: Mapped[RunInstance] = relationship(back_populates="tool_calls_rows")


class EvalResult(Base):
    """Official harness outcome for an instance (filled in M7)."""

    __tablename__ = "eval_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_instance_id: Mapped[str] = mapped_column(
        ForeignKey("run_instances.id"), nullable=False, unique=True
    )
    resolved: Mapped[int | None] = mapped_column(Integer, nullable=True)
    harness_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    run_instance: Mapped[RunInstance] = relationship(back_populates="eval_result")
