"""Docker integration: two real SWE-bench instances.

Skipped unless Docker is available. Images are large amd64 pulls.
"""

from __future__ import annotations

import pytest

from sweagent_lab.data.models import Instance
from sweagent_lab.sandbox.docker import DockerSandbox, docker_available
from sweagent_lab.sandbox.resources import SandboxResources

# Real SWE-bench Lite instance ids + base commits (test split).
_REAL_INSTANCES = (
    Instance(
        instance_id="django__django-11099",
        repo="django/django",
        base_commit="d26b2424437dabeeca94d7900b37d2df4410da0c",
        problem_statement="fixture",
        patch="fixture",
        test_patch="fixture",
        hints_text="",
        FAIL_TO_PASS=[],
        PASS_TO_PASS=[],
    ),
    Instance(
        instance_id="sympy__sympy-20590",
        repo="sympy/sympy",
        base_commit="cffd4e0f86fefd4802349a9f9b19ed70934ea354",
        problem_statement="fixture",
        patch="fixture",
        test_patch="fixture",
        hints_text="",
        FAIL_TO_PASS=[],
        PASS_TO_PASS=[],
    ),
)


@pytest.fixture(scope="module")
def require_docker() -> None:
    if not docker_available():
        pytest.skip("Docker engine not available")


@pytest.mark.docker
@pytest.mark.parametrize("instance", _REAL_INSTANCES, ids=lambda i: i.instance_id)
def test_real_instance_exec_edit_diff_cleanup(
    require_docker: None,
    instance: Instance,
) -> None:
    """Acceptance: command, file edit, git diff, and cleanup on a real image."""
    marker = f"sweagent_lab_m2_{instance.instance_id.replace('/', '_')}"
    relative = f"sweagent_lab_m2_{instance.instance_id.split('__')[-1]}.txt"
    resources = SandboxResources(mem_limit="2g", nano_cpus=1_000_000_000, pids_limit=128)

    with DockerSandbox(resources=resources, pull=True) as sandbox:
        sandbox.start(instance)

        who = sandbox.exec("pwd && git rev-parse HEAD", timeout=60.0)
        assert who.exit_code == 0
        assert "/testbed" in who.stdout
        assert instance.base_commit in who.stdout

        sandbox.write_file(relative, f"{marker}\n")
        content = sandbox.read_file(relative)
        assert content.decode("utf-8") == f"{marker}\n"

        diff = sandbox.get_diff()
        assert relative in diff
        assert marker in diff

        container = sandbox._container
        assert container is not None
        container.reload()
        container_id = container.id

    # Context manager must remove the container.
    import docker

    client = docker.from_env()
    ids = {c.id for c in client.containers.list(all=True)}
    assert container_id not in ids
