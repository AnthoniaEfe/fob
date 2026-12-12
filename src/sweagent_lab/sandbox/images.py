"""SWE-bench instance image naming."""

from sweagent_lab.data.models import Instance

_DEFAULT_NAMESPACE = "docker.io/swebench"
_DEFAULT_ARCH = "x86_64"


def swebench_image_name(
    instance: Instance | str,
    *,
    namespace: str = _DEFAULT_NAMESPACE,
    arch: str = _DEFAULT_ARCH,
    tag: str = "latest",
) -> str:
    """Return the published SWE-bench eval image for ``instance``.

    Docker Hub rejects ``__`` in image names. The official convention replaces
    ``__`` with ``_1776_`` and lowercases the full reference, e.g.
    ``docker.io/swebench/sweb.eval.x86_64.astropy_1776_astropy-7336:latest``.
    """
    instance_id = instance.instance_id if isinstance(instance, Instance) else instance
    compatible = instance_id.replace("__", "_1776_")
    return f"{namespace}/sweb.eval.{arch}.{compatible}:{tag}".lower()
