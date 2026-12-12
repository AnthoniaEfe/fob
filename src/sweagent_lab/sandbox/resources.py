"""Resource limits applied to each sandbox container."""

from pydantic import BaseModel, ConfigDict, Field


class SandboxResources(BaseModel):
    """CPU, memory, and process limits. Network is always disabled."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mem_limit: str = Field(default="4g", description="Docker memory limit, e.g. 4g.")
    nano_cpus: int = Field(
        default=2_000_000_000,
        ge=1,
        description="CPU quota in nanoseconds of CPU time per second (2e9 ~= 2 CPUs).",
    )
    pids_limit: int = Field(default=256, ge=1, description="Max processes in the container.")
