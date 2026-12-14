"""Unit tests for each tool against FakeSandbox."""

from __future__ import annotations

from pathlib import Path

import pytest

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.tools.factory import build_default_registry
from sweagent_lab.tools.limits import TRUNCATION_MARKER, ToolLimits
from sweagent_lab.tools.registry import ToolRegistry


@pytest.fixture
def sandbox(tmp_path: Path) -> FakeSandbox:
    sb = FakeSandbox(tmp_path)
    sb.start(make_instance())
    sb.write_file("hello.py", "def greet():\n    return 'hi'\n")
    sb.write_file("pkg/util.py", "VALUE = 1\nVALUE = 1\n")
    return sb


@pytest.fixture
def registry(sandbox: FakeSandbox) -> ToolRegistry:
    return build_default_registry(sandbox, ToolLimits(max_output_chars=20_000))


def test_registry_lists_nine_openai_schemas(registry: ToolRegistry) -> None:
    names = registry.names()
    assert names == [
        "read_file",
        "edit_file",
        "create_file",
        "list_dir",
        "grep",
        "run_command",
        "run_tests",
        "git_diff",
        "submit",
    ]
    schemas = registry.list_schemas()
    assert len(schemas) == 9
    assert schemas[0]["type"] == "function"
    assert schemas[0]["function"]["name"] == "read_file"  # type: ignore[index]


def test_read_file_ok_and_missing(registry: ToolRegistry) -> None:
    ok = registry.run("read_file", {"path": "hello.py"})
    assert ok.ok
    assert "greet" in ok.output
    missing = registry.run("read_file", {"path": "nope.py"})
    assert not missing.ok
    assert missing.error is not None
    assert "not found" in missing.error


def test_edit_file_unique_missing_ambiguous(registry: ToolRegistry, sandbox: FakeSandbox) -> None:
    ok = registry.run(
        "edit_file",
        {"path": "hello.py", "old_str": "return 'hi'", "new_str": "return 'hey'"},
    )
    assert ok.ok
    assert "hey" in sandbox.read_file("hello.py").decode()

    missing = registry.run(
        "edit_file",
        {"path": "hello.py", "old_str": "no_such_token", "new_str": "x"},
    )
    assert not missing.ok
    assert missing.error is not None
    assert "matches=0" in missing.error

    ambiguous = registry.run(
        "edit_file",
        {"path": "pkg/util.py", "old_str": "VALUE = 1", "new_str": "VALUE = 2"},
    )
    assert not ambiguous.ok
    assert ambiguous.error is not None
    assert "matches=2" in ambiguous.error
    assert "ambiguous" in ambiguous.error


def test_create_file_ok_and_exists(registry: ToolRegistry) -> None:
    ok = registry.run("create_file", {"path": "new.txt", "content": "abc\n"})
    assert ok.ok
    exists = registry.run("create_file", {"path": "hello.py", "content": "x"})
    assert not exists.ok
    assert exists.error is not None
    assert "already exists" in exists.error


def test_list_dir(registry: ToolRegistry) -> None:
    result = registry.run("list_dir", {"path": "."})
    assert result.ok
    assert "hello.py" in result.output


def test_grep_finds_pattern(registry: ToolRegistry) -> None:
    result = registry.run("grep", {"pattern": "greet", "path": "."})
    assert result.ok
    assert "greet" in result.output


def test_run_command_ok_and_timeout(registry: ToolRegistry) -> None:
    ok = registry.run("run_command", {"command": "echo hello", "timeout": 5})
    assert ok.ok
    assert "hello" in ok.output

    timed = registry.run("run_command", {"command": "sleep 2", "timeout": 0.2})
    assert not timed.ok
    assert timed.error is not None
    assert "timed out" in timed.error.lower()


def test_run_tests_success_and_failure(registry: ToolRegistry, sandbox: FakeSandbox) -> None:
    sandbox.write_file("tests/test_ok.py", "def test_ok():\n    assert True\n")
    # Prefer a portable command that does not require pytest installed.
    ok = registry.run("run_tests", {"command": "python -c 'assert True'", "timeout": 10})
    assert ok.ok

    bad = registry.run("run_tests", {"command": "python -c 'assert False'", "timeout": 10})
    assert not bad.ok
    assert bad.error is not None


def test_git_diff_and_submit(registry: ToolRegistry, sandbox: FakeSandbox) -> None:
    sandbox.write_file("extra.txt", "extra\n")
    diff = registry.run("git_diff", {})
    assert diff.ok
    assert "extra.txt" in diff.output

    submitted = registry.run("submit", {})
    assert submitted.ok
    assert "submitted=true" in submitted.output
    assert "extra.txt" in submitted.output


def test_path_escape_returns_error_not_raise(registry: ToolRegistry) -> None:
    result = registry.run("read_file", {"path": "../outside.txt"})
    assert not result.ok
    assert result.error is not None
    assert "escape" in result.error.lower() or "workspace" in result.error.lower()


def test_truncation_sets_flag(sandbox: FakeSandbox) -> None:
    limits = ToolLimits(max_output_chars=40)
    registry = build_default_registry(sandbox, limits)
    sandbox.write_file("big.txt", "x" * 200)
    result = registry.run("read_file", {"path": "big.txt"})
    assert result.ok
    assert result.truncated
    assert TRUNCATION_MARKER in result.output
    assert len(result.output) <= 40
