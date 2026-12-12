"""Per-instance execution sandboxes."""

from sweagent_lab.sandbox.docker import DockerSandbox, docker_available
from sweagent_lab.sandbox.images import swebench_image_name
from sweagent_lab.sandbox.protocol import ExecResult, Sandbox
from sweagent_lab.sandbox.resources import SandboxResources

__all__ = [
    "DockerSandbox",
    "ExecResult",
    "Sandbox",
    "SandboxResources",
    "docker_available",
    "swebench_image_name",
]
