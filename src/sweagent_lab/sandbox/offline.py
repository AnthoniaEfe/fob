"""Offline sandbox for eval pilots and tests (temp git workspace)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from types import TracebackType

from sweagent_lab.data.models import Instance
from sweagent_lab.sandbox.host_exec import prefer_login_free_bash, run_confined
from sweagent_lab.sandbox.paths import resolve_workspace_path
from sweagent_lab.sandbox.protocol import (
    ExecResult,
    SandboxError,
    SandboxNotStartedError,
    SandboxPathError,
)

WORKSPACE_NAME = "testbed"


class OfflineSandbox:
    """Sandbox over a temporary git repo. Implements the Sandbox protocol.

    Shell and setup commands run under :func:`run_confined` (scrubbed env +
    OS filesystem jail). Fail-closed if the platform jail is unavailable.
    """

    def __init__(self, root: Path) -> None:
        self._root = root
        self._workspace = root / WORKSPACE_NAME
        self._started = False
        self._instance: Instance | None = None

    @property
    def workspace(self) -> Path:
        return self._workspace

    def __enter__(self) -> OfflineSandbox:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stop()

    def start(self, instance: Instance) -> None:
        self._workspace.mkdir(parents=True, exist_ok=True)
        if not (self._workspace / ".git").exists():
            # Empty template avoids writing hook samples (blocked in some sandboxes).
            self._run_host(["git", "init", "--template="], cwd=self._workspace)
            self._run_host(
                ["git", "config", "user.email", "test@example.com"],
                cwd=self._workspace,
            )
            self._run_host(["git", "config", "user.name", "Test"], cwd=self._workspace)
            readme = self._workspace / "README.md"
            if not readme.exists():
                readme.write_text("repo\n", encoding="utf-8")
            self._run_host(["git", "add", "-A"], cwd=self._workspace)
            self._run_host(
                ["git", "commit", "-m", "init", "--allow-empty"],
                cwd=self._workspace,
            )
        self._instance = instance
        self._started = True

    def exec(self, cmd: str | Sequence[str], *, timeout: float) -> ExecResult:
        self._require_started()
        if isinstance(cmd, str):
            argv: list[str] = prefer_login_free_bash(["bash", "-lc", cmd])
        else:
            argv = prefer_login_free_bash(list(cmd))
        return run_confined(argv, cwd=self._workspace, timeout=timeout)

    def read_file(self, path: str) -> bytes:
        self._require_started()
        target = self._resolve(path)
        if not target.is_file():
            raise FileNotFoundError(path)
        return target.read_bytes()

    def write_file(self, path: str, content: bytes | str) -> None:
        self._require_started()
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content.encode("utf-8") if isinstance(content, str) else content
        target.write_bytes(data)

    def get_diff(self) -> str:
        self._require_started()
        self._run_host(["git", "add", "-A"], cwd=self._workspace)
        try:
            result = run_confined(
                ["git", "diff", "--cached", "--binary"],
                cwd=self._workspace,
                timeout=60.0,
            )
            if result.exit_code != 0:
                raise SandboxError(result.stderr)
            return result.stdout
        finally:
            run_confined(
                ["git", "reset", "HEAD", "--quiet"],
                cwd=self._workspace,
                timeout=60.0,
            )

    def stop(self) -> None:
        self._started = False
        self._instance = None

    def _require_started(self) -> None:
        if not self._started:
            raise SandboxNotStartedError("sandbox has not been started")

    def _resolve(self, path: str) -> Path:
        resolved = resolve_workspace_path(path, workspace="/testbed")
        relative = resolved.removeprefix("/testbed").lstrip("/")
        target = (self._workspace / relative).resolve()
        try:
            target.relative_to(self._workspace.resolve())
        except ValueError as exc:
            raise SandboxPathError(f"path escapes workspace: {path}") from exc
        return target

    @staticmethod
    def _run_host(argv: list[str], *, cwd: Path) -> None:
        result = run_confined(argv, cwd=cwd, timeout=120.0)
        if result.exit_code != 0:
            raise SandboxError(f"{' '.join(argv)} failed: {result.stderr}")
