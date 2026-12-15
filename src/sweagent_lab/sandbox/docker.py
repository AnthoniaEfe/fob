"""Docker-backed sandbox using published SWE-bench instance images."""

from __future__ import annotations

import atexit
import io
import shlex
import tarfile
import threading
import weakref
from collections.abc import Sequence
from pathlib import PurePosixPath
from types import TracebackType
from typing import Any

from sweagent_lab.data.models import Instance
from sweagent_lab.sandbox.images import swebench_image_name
from sweagent_lab.sandbox.paths import resolve_workspace_path
from sweagent_lab.sandbox.protocol import ExecResult, SandboxError, SandboxNotStartedError
from sweagent_lab.sandbox.resources import SandboxResources

WORKSPACE = "/testbed"
SANDBOX_LABEL = "sweagent_lab.sandbox"
# Explicit empty map: never forward host API keys / secrets into the container.
EMPTY_CONTAINER_ENV: dict[str, str] = {}
_ACTIVE_SANDBOXES: weakref.WeakSet[DockerSandbox] = weakref.WeakSet()
_ATEXIT_REGISTERED = False
_ATEXIT_LOCK = threading.Lock()


def docker_available() -> bool:
    """Return True when the Docker engine responds to a ping."""
    try:
        import docker
        from docker.errors import DockerException
    except ImportError:
        return False
    try:
        client = docker.from_env()
        client.ping()
    except (DockerException, OSError):
        return False
    return True


def _register_atexit() -> None:
    global _ATEXIT_REGISTERED
    with _ATEXIT_LOCK:
        if _ATEXIT_REGISTERED:
            return
        atexit.register(_cleanup_all_sandboxes)
        _ATEXIT_REGISTERED = True


def _cleanup_all_sandboxes() -> None:
    for sandbox in list(_ACTIVE_SANDBOXES):
        try:
            sandbox.stop()
        except Exception:
            pass


class DockerSandbox:
    """One Docker container per instance; network disabled; crash-safe cleanup."""

    def __init__(
        self,
        *,
        resources: SandboxResources | None = None,
        pull: bool = True,
        platform: str = "linux/amd64",
        client: Any | None = None,
    ) -> None:
        self._resources = resources or SandboxResources()
        self._pull = pull
        self._platform = platform
        self._client = client
        self._container: Any | None = None
        self._instance: Instance | None = None
        self._stopped = True

    def __enter__(self) -> DockerSandbox:
        _register_atexit()
        _ACTIVE_SANDBOXES.add(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stop()

    def start(self, instance: Instance) -> None:
        """Pull/create a SWE-bench instance container at ``base_commit``."""
        if self._container is not None and not self._stopped:
            raise SandboxError("sandbox already started; call stop() first")

        client = self._ensure_client()
        image = swebench_image_name(instance)
        if self._pull:
            client.images.pull(image, platform=self._platform)

        container = client.containers.create(
            image=image,
            command=["sleep", "infinity"],
            working_dir=WORKSPACE,
            network_mode="none",
            # Never forward host credentials into the container.
            environment=dict(EMPTY_CONTAINER_ENV),
            mem_limit=self._resources.mem_limit,
            nano_cpus=self._resources.nano_cpus,
            pids_limit=self._resources.pids_limit,
            labels={
                SANDBOX_LABEL: "1",
                f"{SANDBOX_LABEL}.instance_id": instance.instance_id,
            },
            platform=self._platform,
            tty=False,
            stdin_open=False,
            detach=True,
        )
        try:
            container.start()
            self._container = container
            self._instance = instance
            self._stopped = False
            _register_atexit()
            _ACTIVE_SANDBOXES.add(self)
            self._reset_to_base_commit(instance.base_commit)
        except Exception:
            self._force_remove(container)
            self._container = None
            self._instance = None
            self._stopped = True
            raise

    def exec(self, cmd: str | Sequence[str], *, timeout: float) -> ExecResult:
        """Run ``cmd`` in ``/testbed`` with a hard timeout in seconds."""
        container = self._require_container()
        if timeout <= 0:
            raise ValueError(f"timeout must be positive, got {timeout}")

        argv = ["bash", "-lc", cmd] if isinstance(cmd, str) else list(cmd)
        wrapped = ["timeout", "-k", "5s", f"{int(timeout)}s", *argv]
        exit_code, output = container.exec_run(
            wrapped,
            workdir=WORKSPACE,
            demux=True,
            user="root",
            environment=dict(EMPTY_CONTAINER_ENV),
        )
        # 127 => timeout(1) missing in the image; enforce on the host instead.
        if int(exit_code) == 127:
            exit_code, output = self._exec_with_host_timeout(container, argv, timeout=timeout)
            stdout_b, stderr_b = _split_demux(output)
            timed_out = int(exit_code) == -1
            return ExecResult(
                exit_code=124 if timed_out else int(exit_code),
                stdout=stdout_b.decode("utf-8", errors="replace"),
                stderr=stderr_b.decode("utf-8", errors="replace"),
                timed_out=timed_out,
            )

        stdout_b, stderr_b = _split_demux(output)
        timed_out = int(exit_code) == 124
        return ExecResult(
            exit_code=int(exit_code),
            stdout=stdout_b.decode("utf-8", errors="replace"),
            stderr=stderr_b.decode("utf-8", errors="replace"),
            timed_out=timed_out,
        )

    def read_file(self, path: str) -> bytes:
        """Read a workspace file via the Docker archive API."""
        container = self._require_container()
        resolved = resolve_workspace_path(path, workspace=WORKSPACE)
        bits, _stat = container.get_archive(resolved)
        buffer = io.BytesIO()
        for chunk in bits:
            buffer.write(chunk)
        buffer.seek(0)
        with tarfile.open(fileobj=buffer, mode="r:") as archive:
            members = [member for member in archive.getmembers() if member.isfile()]
            if not members:
                raise FileNotFoundError(resolved)
            extracted = archive.extractfile(members[0])
            if extracted is None:
                raise FileNotFoundError(resolved)
            return extracted.read()

    def write_file(self, path: str, content: bytes | str) -> None:
        """Write a workspace file, creating parent directories as needed."""
        container = self._require_container()
        resolved = resolve_workspace_path(path, workspace=WORKSPACE)
        data = content.encode("utf-8") if isinstance(content, str) else content
        parent = str(PurePosixPath(resolved).parent)
        mkdir = container.exec_run(["mkdir", "-p", parent], user="root")
        if int(mkdir.exit_code) != 0:
            raise SandboxError(f"failed to create parent directory for {resolved}")

        name = PurePosixPath(resolved).name
        tar_stream = io.BytesIO()
        with tarfile.open(fileobj=tar_stream, mode="w") as archive:
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        tar_stream.seek(0)
        if not container.put_archive(parent, tar_stream.getvalue()):
            raise SandboxError(f"failed to write file: {resolved}")

    def get_diff(self) -> str:
        """Return unified diff vs HEAD, including untracked files.

        Temporarily stages with ``git add -A``, reads ``git diff --cached``,
        then ``git reset`` restores the index.
        """
        container = self._require_container()
        add = container.exec_run(["git", "add", "-A"], workdir=WORKSPACE)
        if int(add.exit_code) != 0:
            raise SandboxError("git add -A failed inside sandbox")
        try:
            diff = container.exec_run(
                ["git", "diff", "--cached", "--binary"],
                workdir=WORKSPACE,
                demux=True,
            )
            stdout_b, stderr_b = _split_demux(diff.output)
            if int(diff.exit_code) != 0:
                err = stderr_b.decode("utf-8", errors="replace")
                raise SandboxError(f"git diff --cached failed: {err}")
            return stdout_b.decode("utf-8", errors="replace")
        finally:
            container.exec_run(["git", "reset", "HEAD", "--quiet"], workdir=WORKSPACE)

    def stop(self) -> None:
        """Stop and remove the container. Safe to call more than once."""
        container = self._container
        self._container = None
        self._instance = None
        self._stopped = True
        _ACTIVE_SANDBOXES.discard(self)
        if container is None:
            return
        self._force_remove(container)

    def _ensure_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import docker
        except ImportError as exc:  # pragma: no cover
            raise SandboxError("docker package is required for DockerSandbox") from exc
        self._client = docker.from_env()
        return self._client

    def _require_container(self) -> Any:
        if self._container is None or self._stopped:
            raise SandboxNotStartedError("sandbox has not been started")
        return self._container

    def _reset_to_base_commit(self, base_commit: str) -> None:
        result = self.exec(
            f"git reset --hard {shlex.quote(base_commit)} && git clean -fdx",
            timeout=120.0,
        )
        if result.timed_out or result.exit_code != 0:
            raise SandboxError(
                "failed to reset sandbox to base_commit "
                f"{base_commit}: exit={result.exit_code} stderr={result.stderr!r}"
            )
        head = self.exec("git rev-parse HEAD", timeout=30.0)
        if head.exit_code != 0 or head.stdout.strip() != base_commit:
            raise SandboxError(
                f"sandbox HEAD {head.stdout.strip()!r} != base_commit {base_commit!r}"
            )

    def _exec_with_host_timeout(
        self,
        container: Any,
        cmd: list[str],
        *,
        timeout: float,
    ) -> tuple[int, tuple[bytes, bytes]]:
        result: dict[str, Any] = {}
        error: list[BaseException] = []

        def runner() -> None:
            try:
                exit_code, output = container.exec_run(
                    cmd,
                    workdir=WORKSPACE,
                    demux=True,
                    user="root",
                    environment=dict(EMPTY_CONTAINER_ENV),
                )
                result["exit_code"] = int(exit_code)
                result["output"] = _split_demux(output)
            except BaseException as exc:
                error.append(exc)

        thread = threading.Thread(target=runner, name="sandbox-exec", daemon=True)
        thread.start()
        thread.join(timeout)
        if thread.is_alive():
            try:
                container.exec_run(["bash", "-lc", "kill -9 -1"], user="root")
            except Exception:
                pass
            thread.join(5.0)
            return -1, (b"", b"command timed out")
        if error:
            raise error[0]
        output = result["output"]
        assert isinstance(output, tuple)
        return int(result["exit_code"]), output

    @staticmethod
    def _force_remove(container: Any) -> None:
        try:
            container.reload()
            if getattr(container, "status", None) == "running":
                container.stop(timeout=10)
        except Exception:
            pass
        try:
            container.remove(force=True)
        except Exception:
            pass


def _split_demux(output: Any) -> tuple[bytes, bytes]:
    if output is None:
        return b"", b""
    if isinstance(output, tuple) and len(output) == 2:
        stdout = output[0] or b""
        stderr = output[1] or b""
        return bytes(stdout), bytes(stderr)
    if isinstance(output, (bytes, bytearray)):
        return bytes(output), b""
    return b"", b""
