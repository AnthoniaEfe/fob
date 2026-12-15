"""Offline unit tests for sandbox helpers and mocked DockerSandbox."""

from __future__ import annotations

import io
import tarfile
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest

from sweagent_lab.data.models import Instance
from sweagent_lab.sandbox.docker import DockerSandbox
from sweagent_lab.sandbox.images import swebench_image_name
from sweagent_lab.sandbox.paths import resolve_workspace_path
from sweagent_lab.sandbox.protocol import SandboxNotStartedError, SandboxPathError


class _FakeExec:
    """Mimic docker.models.containers.ExecResult (exit_code, output)."""

    def __init__(self, exit_code: int, output: Any) -> None:
        self.exit_code = exit_code
        self.output = output

    def __iter__(self) -> Iterator[Any]:
        return iter((self.exit_code, self.output))


def _instance() -> Instance:
    return Instance(
        instance_id="django__django-11099",
        repo="django/django",
        base_commit="d26b2424437dabeeca94d7900b37d2df4410da0c",
        problem_statement="problem",
        patch="patch",
        test_patch="test_patch",
        hints_text="",
        FAIL_TO_PASS=[],
        PASS_TO_PASS=[],
    )


def test_swebench_image_name_replaces_dunder() -> None:
    name = swebench_image_name("django__django-11099")
    assert name == ("docker.io/swebench/sweb.eval.x86_64.django_1776_django-11099:latest")
    assert "__" not in name.split("/")[-1]


def test_resolve_workspace_path_rejects_escape() -> None:
    assert resolve_workspace_path("a/b.py") == "/testbed/a/b.py"
    assert resolve_workspace_path("/testbed/a.py") == "/testbed/a.py"
    with pytest.raises(SandboxPathError):
        resolve_workspace_path("../etc/passwd")
    with pytest.raises(SandboxPathError):
        resolve_workspace_path("/etc/passwd")


def test_ops_require_start() -> None:
    sandbox = DockerSandbox(client=MagicMock(), pull=False)
    with pytest.raises(SandboxNotStartedError):
        sandbox.exec("true", timeout=1.0)


def _tar_bytes(filename: str, content: bytes) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        info = tarfile.TarInfo(name=filename)
        info.size = len(content)
        archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def test_mocked_lifecycle_exec_write_diff_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    planted = "sk-host-key-must-not-reach-container"
    monkeypatch.setenv("OPENAI_API_KEY", planted)

    instance = _instance()
    container = MagicMock()
    container.status = "running"
    container.exec_run.side_effect = _exec_side_effect(instance.base_commit)
    container.get_archive.return_value = (iter([_tar_bytes("hello.txt", b"hi")]), {"size": 2})
    container.put_archive.return_value = True

    client = MagicMock()
    client.images.pull.return_value = None
    client.containers.create.return_value = container

    with DockerSandbox(client=client, pull=True) as sandbox:
        sandbox.start(instance)
        result = sandbox.exec("echo hi", timeout=5.0)
        assert result.exit_code == 0
        assert "hi" in result.stdout
        sandbox.write_file("pkg/hello.txt", "hello")
        assert sandbox.read_file("hello.txt") == b"hi"
        diff = sandbox.get_diff()
        assert "dummy.diff" in diff

    client.images.pull.assert_called()
    create_kwargs = client.containers.create.call_args.kwargs
    assert create_kwargs["network_mode"] == "none"
    assert create_kwargs["working_dir"] == "/testbed"
    assert create_kwargs["environment"] == {}
    assert planted not in str(create_kwargs.values())
    assert "mem_limit" in create_kwargs

    agent_exec_calls = [
        call
        for call in container.exec_run.call_args_list
        if "echo hi" in " ".join(str(a) for a in call.args)
        or (
            call.args
            and isinstance(call.args[0], list)
            and any("echo hi" in str(part) for part in call.args[0])
        )
    ]
    assert agent_exec_calls
    for call in agent_exec_calls:
        assert call.kwargs.get("environment") == {}

    container.stop.assert_called()
    container.remove.assert_called()
    assert sandbox._container is None


def test_docker_exec_passes_empty_environment() -> None:
    """Agent-facing exec_run must not inject host env."""
    instance = _instance()
    container = MagicMock()
    container.status = "running"
    container.exec_run.side_effect = _exec_side_effect(instance.base_commit)
    client = MagicMock()
    client.containers.create.return_value = container

    sandbox = DockerSandbox(client=client, pull=False)
    sandbox.start(instance)
    sandbox.exec("echo hi", timeout=5.0)

    echo_calls = [
        c
        for c in container.exec_run.call_args_list
        if c.args and isinstance(c.args[0], list) and any("echo hi" in str(p) for p in c.args[0])
    ]
    assert echo_calls
    assert echo_calls[0].kwargs["environment"] == {}
    sandbox.stop()


def _exec_side_effect(base_commit: str) -> Any:
    def run(cmd: Any, **_kwargs: Any) -> _FakeExec:
        flat = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
        if "git reset --hard" in flat or "git clean" in flat:
            return _FakeExec(0, (b"", b""))
        if "git rev-parse HEAD" in flat:
            return _FakeExec(0, (base_commit.encode(), b""))
        if "echo hi" in flat:
            return _FakeExec(0, (b"hi\n", b""))
        if isinstance(cmd, list) and cmd[:2] == ["mkdir", "-p"]:
            return _FakeExec(0, b"")
        if cmd == ["git", "add", "-A"]:
            return _FakeExec(0, b"")
        if isinstance(cmd, list) and cmd[:3] == ["git", "diff", "--cached"]:
            return _FakeExec(0, (b"dummy.diff\n", b""))
        if isinstance(cmd, list) and cmd[:2] == ["git", "reset"]:
            return _FakeExec(0, b"")
        return _FakeExec(0, (b"", b""))

    return run
