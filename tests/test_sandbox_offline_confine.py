"""OfflineSandbox must not leak host env secrets or host gold fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from fake_sandbox import make_instance
from sweagent_lab.sandbox.host_exec import minimal_environ
from sweagent_lab.sandbox.offline import OfflineSandbox


@pytest.fixture
def started(tmp_path: Path) -> OfflineSandbox:
    sb = OfflineSandbox(tmp_path)
    sb.start(make_instance())
    return sb


def test_exec_hides_host_api_key(started: OfflineSandbox, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-should-not-leak")
    cmd = 'echo "[$OPENAI_API_KEY]"; printenv OPENAI_API_KEY || true'
    result = started.exec(cmd, timeout=10.0)
    assert result.exit_code == 0
    assert "sk-test-should-not-leak" not in result.stdout
    assert "sk-test-should-not-leak" not in result.stderr
    assert "[]" in result.stdout or result.stdout.strip() == "[]"


def test_exec_cannot_read_host_gold_fixture(started: OfflineSandbox, tmp_path: Path) -> None:
    outside = tmp_path.parent / f"gold_outside_{tmp_path.name}.txt"
    outside.write_text("GOLD_HINTS_UNIQUE_TOKEN_leak_check\n", encoding="utf-8")
    try:
        result = started.exec(f"cat {outside.resolve()}", timeout=10.0)
        assert "GOLD_HINTS_UNIQUE_TOKEN_leak_check" not in result.stdout
        combined = result.stdout + result.stderr
        assert result.exit_code != 0 or "GOLD_HINTS_UNIQUE_TOKEN_leak_check" not in combined
    finally:
        outside.unlink(missing_ok=True)


def test_exec_can_read_workspace_file(started: OfflineSandbox) -> None:
    target = started.workspace / "note.txt"
    target.write_text("workspace-ok\n", encoding="utf-8")
    result = started.exec("cat note.txt", timeout=10.0)
    assert result.exit_code == 0
    assert "workspace-ok" in result.stdout


def test_start_git_and_echo_still_work(tmp_path: Path) -> None:
    sb = OfflineSandbox(tmp_path)
    sb.start(make_instance())
    assert (sb.workspace / ".git").is_dir()
    result = sb.exec("echo hi", timeout=10.0)
    assert result.exit_code == 0
    assert "hi" in result.stdout


def test_minimal_environ_excludes_host_keys(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-x")
    monkeypatch.setenv("DATABASE_URL", "postgres://secret")
    env = minimal_environ(tmp_path)
    assert "OPENAI_API_KEY" not in env
    assert "DATABASE_URL" not in env
    assert env["HOME"] == str(tmp_path.resolve())
