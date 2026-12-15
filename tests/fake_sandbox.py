"""Temp-directory Sandbox for offline tool tests — aliases OfflineSandbox."""

from __future__ import annotations

from sweagent_lab.data.models import Instance
from sweagent_lab.sandbox.offline import OfflineSandbox

# Same confinement boundary as production offline eval.
FakeSandbox = OfflineSandbox


def make_instance() -> Instance:
    """Minimal Instance for FakeSandbox.start."""
    return Instance(
        instance_id="fake__repo-1",
        repo="fake/repo",
        base_commit="0" * 40,
        problem_statement="problem",
        patch="patch",
        test_patch="test_patch",
        hints_text="",
        FAIL_TO_PASS=[],
        PASS_TO_PASS=[],
    )
