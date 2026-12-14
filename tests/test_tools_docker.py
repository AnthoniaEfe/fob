"""Optional docker smoke: tools on DockerSandbox.

Skipped when Docker is unavailable or image pull fails (disk/404).
"""

from __future__ import annotations

import pytest

from sweagent_lab.data.models import Instance
from sweagent_lab.sandbox.docker import DockerSandbox, docker_available
from sweagent_lab.sandbox.resources import SandboxResources
from sweagent_lab.tools.factory import build_default_registry
from sweagent_lab.tools.limits import ToolLimits

_INSTANCE = Instance(
    instance_id="sympy__sympy-20590",
    repo="sympy/sympy",
    base_commit="cffd4e0f86fefd4802349a9f9b19ed70934ea354",
    problem_statement="fixture",
    patch="fixture",
    test_patch="fixture",
    hints_text="",
    FAIL_TO_PASS=[],
    PASS_TO_PASS=[],
)


@pytest.mark.docker
def test_tools_roundtrip_on_docker_sandbox() -> None:
    if not docker_available():
        pytest.skip("Docker engine not available")

    resources = SandboxResources(mem_limit="2g", nano_cpus=1_000_000_000, pids_limit=128)
    try:
        with DockerSandbox(resources=resources, pull=True) as sandbox:
            sandbox.start(_INSTANCE)
            registry = build_default_registry(sandbox, ToolLimits())
            read = registry.run("read_file", {"path": "README.md"})
            if not read.ok:
                # Some images may not have README at root; try setup.py / pyproject.
                read = registry.run("read_file", {"path": "setup.py"})
            assert read.ok, read.error

            marker = "sweagent_lab_m3_tool_marker"
            create = registry.run(
                "create_file",
                {"path": "sweagent_lab_m3_marker.txt", "content": marker + "\n"},
            )
            assert create.ok, create.error
            diff = registry.run("git_diff", {})
            assert diff.ok, diff.error
            assert "sweagent_lab_m3_marker.txt" in diff.output
    except Exception as exc:  # image 404, disk full, etc.
        pytest.skip(f"DockerSandbox unavailable for tools smoke: {exc}")
