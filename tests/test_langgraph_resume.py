"""P2-M2: kill-and-resume via MemorySaver checkpointer."""

from __future__ import annotations

from pathlib import Path

import pytest

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.config.models import BudgetConfig, ModelConfig
from sweagent_lab.data.models import to_agent_task
from sweagent_lab.experiments.variant import multi5_variant
from sweagent_lab.orchestration.budget import SharedBudget
from sweagent_lab.orchestration.langgraph_impl.checkpoint import memory_checkpointer
from sweagent_lab.orchestration.langgraph_impl.orchestrator import LangGraphOrchestrator
from sweagent_lab.orchestration.langgraph_impl.stubs import success_roles


def _model() -> ModelConfig:
    return ModelConfig(
        provider="openai",
        model_id="fake",
        temperature=0.0,
        max_output_tokens=128,
        input_usd_per_1m_tokens=1.0,
        output_usd_per_1m_tokens=2.0,
    )


def test_kill_and_resume_memory_checkpointer(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path / "repo")
    instance = make_instance()
    sandbox.start(instance)
    task = to_agent_task(instance)
    budget = SharedBudget.from_budget_config(
        BudgetConfig(max_steps=50, max_usd=10.0, max_wall_seconds=60)
    )
    checkpointer = memory_checkpointer()
    thread_id = "resume-thread-1"
    roles = success_roles()
    cfg = multi5_variant()

    first = LangGraphOrchestrator(
        roles=roles,
        experiment_model=_model(),
        checkpointer=checkpointer,
        thread_id=thread_id,
        interrupt_after=["developer"],
    )
    partial = first.run(task, sandbox, budget, cfg)
    assert partial.meta.get("interrupted") == "1"
    assert partial.termination_reason == "error"
    assert partial.error == "interrupted"
    assert roles["developer"]._calls == 1
    assert roles["tester"]._calls == 0

    # Drop orchestrator; new instance with same checkpointer + thread resumes.
    del first
    resumed = LangGraphOrchestrator(
        roles=roles,
        experiment_model=_model(),
        checkpointer=checkpointer,
        thread_id=thread_id,
    )
    final = resumed.resume(task, sandbox, budget, cfg)
    assert final.termination_reason == "submit"
    assert final.patch
    assert final.meta.get("interrupted") == "0"
    assert roles["tester"]._calls == 1
    assert roles["reviewer"]._calls == 1


@pytest.mark.services
def test_postgres_checkpointer_smoke() -> None:
    """Optional: Postgres checkpointer opens when compose DB is up.

    Skipped in default ``make test`` via the ``services`` marker.
    """
    import os

    from sweagent_lab.orchestration.langgraph_impl.checkpoint import postgres_checkpointer

    url = os.environ.get(
        "LANGGRAPH_CHECKPOINT_URL",
        "postgresql://sweagent:sweagent@localhost:5432/sweagent_lab",
    )
    try:
        with postgres_checkpointer(url) as saver:
            assert saver is not None
    except Exception as exc:
        pytest.skip(f"postgres checkpointer unavailable: {exc}")
