"""Fail-closed host process confinement for OfflineSandbox.

Agent-visible ``exec`` must not inherit host credentials and must not read
host files outside the workspace (gold fixtures, ``.env``, etc.). Docker is
still the live boundary; this module hardens the offline/FakeSandbox path.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from sweagent_lab.sandbox.protocol import ExecResult, SandboxError

_SAFE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin:/opt/homebrew/bin"


def _interpreter_bin_dir() -> Path:
    """Directory containing the current interpreter (e.g. project ``.venv/bin``)."""
    return Path(sys.executable).resolve().parent


def _interpreter_read_roots() -> list[Path]:
    """Host trees the jail must read so ``python``/stdlib work inside confinement."""
    roots: list[Path] = []
    seen: set[str] = set()
    for raw in (
        _interpreter_bin_dir(),
        Path(sys.prefix),
        Path(sys.base_prefix),
        Path(sys.exec_prefix),
    ):
        resolved = raw.resolve()
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        roots.append(resolved)
    return roots


def minimal_environ(workspace: Path) -> dict[str, str]:
    """Build a scrubbed environment rooted at ``workspace`` (no host secrets)."""
    root = str(workspace.resolve())
    # Prepend the host interpreter bin so ``python`` from the venv remains usable
    # without inheriting the rest of the host environment.
    path = f"{_interpreter_bin_dir()}:{_SAFE_PATH}"
    return {
        "PATH": path,
        "HOME": root,
        "TMPDIR": root,
        "TMP": root,
        "TEMP": root,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PWD": root,
    }


def run_confined(
    argv: Sequence[str],
    *,
    cwd: Path,
    timeout: float | None = None,
) -> ExecResult:
    """Run ``argv`` under a scrubbed env and an OS filesystem jail.

    Raises ``SandboxError`` if no confinement backend is available (fail-closed).
    """
    if not argv:
        raise SandboxError("confined exec requires a non-empty argv")
    workspace = cwd.resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    env = minimal_environ(workspace)
    wrapped = _wrap_confined(list(argv), workspace=workspace, env=env)
    try:
        completed = subprocess.run(
            wrapped,
            cwd=workspace,
            env=env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise SandboxError(f"confinement backend missing: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or b"").decode("utf-8", errors="replace")
        stderr = (exc.stderr or b"").decode("utf-8", errors="replace")
        return ExecResult(
            exit_code=124,
            stdout=stdout,
            stderr=stderr or "timed out",
            timed_out=True,
        )
    return ExecResult(
        exit_code=int(completed.returncode),
        stdout=completed.stdout.decode("utf-8", errors="replace"),
        stderr=completed.stderr.decode("utf-8", errors="replace"),
        timed_out=False,
    )


def _wrap_confined(
    argv: list[str],
    *,
    workspace: Path,
    env: dict[str, str],
) -> list[str]:
    if sys.platform == "darwin":
        return _darwin_sandbox_exec_argv(argv, workspace=workspace)
    if sys.platform.startswith("linux"):
        return _linux_bwrap_argv(argv, workspace=workspace, env=env)
    raise SandboxError(
        f"no confinement backend for platform {sys.platform!r}; "
        "OfflineSandbox requires sandbox-exec (Darwin) or bwrap (Linux)"
    )


def _sbpl_quote(path: str) -> str:
    """Quote a filesystem path for a seatbelt profile literal/subpath."""
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _darwin_sandbox_exec_argv(argv: list[str], *, workspace: Path) -> list[str]:
    sandbox_exec = "/usr/bin/sandbox-exec"
    if not Path(sandbox_exec).is_file():
        raise SandboxError("sandbox-exec not found; required for OfflineSandbox on Darwin")
    root = str(workspace.resolve())
    profile = workspace / ".sweagent_seatbelt.sb"
    read_lines = [
        '  (subpath "/usr")',
        '  (subpath "/bin")',
        '  (subpath "/sbin")',
        '  (subpath "/System")',
        '  (subpath "/Library")',
        '  (subpath "/opt")',
        '  (subpath "/private/etc")',
        '  (subpath "/dev")',
        f"  (subpath {_sbpl_quote(root)})",
    ]
    for interp_root in _interpreter_read_roots():
        # Skip roots already covered by /usr or /opt system allows.
        text = str(interp_root)
        if text in {"/", "/usr", "/bin", "/opt"} or text.startswith(("/usr/", "/bin/", "/opt/")):
            continue
        read_lines.append(f"  (subpath {_sbpl_quote(text)})")
    # Literals for symlink prefixes so path walks to the workspace succeed;
    # content reads outside allowed subpaths remain denied by (deny default).
    profile.write_text(
        "\n".join(
            [
                "(version 1)",
                "(deny default)",
                "(allow process-fork)",
                "(allow process-exec*)",
                "(allow process-info*)",
                "(allow signal)",
                "(allow sysctl-read)",
                "(allow mach-lookup)",
                "(allow mach-register)",
                "(allow file-read-metadata)",
                "(allow file-read*",
                *read_lines,
                '  (literal "/etc")',
                '  (literal "/tmp")',
                '  (literal "/private/tmp")',
                '  (literal "/var")',
                '  (literal "/private")',
                '  (literal "/private/var")',
                '  (literal "/private/var/folders")',
                '  (literal "/")',
                ")",
                "(allow file-write*",
                f"  (subpath {_sbpl_quote(root)})",
                '  (subpath "/dev")',
                ")",
                '(allow file-ioctl (subpath "/dev"))',
                "(allow file-write-data",
                '  (literal "/dev/null")',
                '  (literal "/dev/stdout")',
                '  (literal "/dev/stderr")',
                '  (literal "/dev/tty")',
                ")",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return [sandbox_exec, "-f", str(profile), *argv]


def _linux_bwrap_argv(
    argv: list[str],
    *,
    workspace: Path,
    env: dict[str, str],
) -> list[str]:
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        raise SandboxError("bwrap (bubblewrap) not found; required for OfflineSandbox on Linux")
    root = str(workspace.resolve())
    # Mount order matters: --tmpfs /tmp must come *before* binding a workspace
    # that lives under /tmp (pytest default on Linux CI). Later mounts win, so
    # binding after tmpfs keeps the workspace visible while still hiding host
    # /tmp contents.
    cmd: list[str] = [
        bwrap,
        "--unshare-net",
        "--die-with-parent",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--clearenv",
    ]
    for key, value in env.items():
        cmd.extend(["--setenv", key, value])
    for host_path in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/opt"):
        if Path(host_path).exists():
            cmd.extend(["--ro-bind", host_path, host_path])
    # Some distros put dynamic linker bits under /lib32.
    if Path("/lib32").exists():
        cmd.extend(["--ro-bind", "/lib32", "/lib32"])
    for interp_root in _interpreter_read_roots():
        text = str(interp_root)
        # Avoid duplicate binds of trees already covered above.
        if text in {"/usr", "/bin", "/opt", "/lib", "/lib64"} or text.startswith(
            ("/usr/", "/bin/", "/opt/", "/lib/", "/lib64/")
        ):
            continue
        if interp_root.exists():
            cmd.extend(["--ro-bind", text, text])
    cmd.extend(["--bind", root, root, "--chdir", root])
    cmd.extend(argv)
    return cmd


def prefer_login_free_bash(argv: list[str]) -> list[str]:
    """Rewrite ``bash -lc`` to ``bash --noprofile --norc -c`` (avoid host rc files)."""
    if len(argv) >= 3 and Path(argv[0]).name == "bash" and argv[1] == "-lc":
        return [argv[0], "--noprofile", "--norc", "-c", *argv[2:]]
    return argv
