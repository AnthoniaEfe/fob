"""Live 5-instance smoke through SingleAgentOrchestrator (skip-gated)."""

from __future__ import annotations

import os

import pytest

from sweagent_lab.sandbox.docker import docker_available

pytestmark = [pytest.mark.live, pytest.mark.docker]


@pytest.mark.skipif(
    not os.environ.get("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY required for live orchestrator smoke",
)
@pytest.mark.skipif(not docker_available(), reason="Docker required for live sandbox")
def test_live_orchestrator_five_instance_smoke() -> None:
    """Acceptance hook: live path via eval → SingleAgentOrchestrator.

    Not auto-run in default CI (`make test` deselects live/docker). Requires a
    frozen Lite/Verified config with real instance IDs (not pilot__* fixtures).
    When ready: ``pytest -m live tests/test_orchestrator_live_smoke.py`` with
    Docker + API key + a live experiment YAML.
    """
    pytest.skip(
        "live 5-instance smoke needs a frozen Lite subset (real SWE-bench IDs); "
        "orchestrator wiring is covered offline by test_orchestrator_single"
    )
