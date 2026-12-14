"""Sandbox protocol shared by Docker and future backends."""

from __future__ import annotations

from collections.abc import Sequence
from types import TracebackType
from typing import Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict

from sweagent_lab.data.models import Instance


class ExecResult(BaseModel):
    """Structured result of a sandbox command."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False


@runtime_checkable
class Sandbox(Protocol):
    """One isolated workspace per SWE-bench instance."""

    def start(self, instance: Instance) -> None:
        """Create the workspace at ``instance.base_commit``."""

    def exec(self, cmd: str | Sequence[str], *, timeout: float) -> ExecResult:
        """Run a command in the workspace with a hard timeout in seconds."""

    def read_file(self, path: str) -> bytes:
        """Read a file relative to the workspace root."""

    def write_file(self, path: str, content: bytes | str) -> None:
        """Write a file relative to the workspace root, creating parents."""

    def get_diff(self) -> str:
        """Return a unified diff of workspace changes against HEAD."""

    def stop(self) -> None:
        """Stop and remove the workspace. Idempotent."""

    def __enter__(self) -> Self:
        """Return self for ``with`` usage. Caller still invokes ``start``."""

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Always call ``stop`` on exit."""


class SandboxError(RuntimeError):
    """Base error for sandbox failures."""


class SandboxNotStartedError(SandboxError):
    """Raised when an operation needs a started sandbox."""


class SandboxPathError(SandboxError, ValueError):
    """Raised when a path escapes the workspace root."""


class ExecTimeoutError(SandboxError):
    """Raised when a command exceeds its timeout and was killed.

    Prefer returning ``ExecResult(timed_out=True)`` from ``exec``; this exists
    for callers that opt into fail-fast wrappers.
    """

    def __init__(self, message: str, *, result: ExecResult) -> None:
        super().__init__(message)
        self.result = result
