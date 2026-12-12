"""SWE-bench instance loading and leakage-safe agent views."""

from sweagent_lab.data.loader import (
    DATASET_REPOS,
    load_dataset_rows,
    load_instances,
    parse_instance,
    resolve_instances,
)
from sweagent_lab.data.models import FORBIDDEN_AGENT_FIELDS, AgentTask, Instance, to_agent_task
from sweagent_lab.data.subset import require_frozen_subset, select_instance_ids

__all__ = [
    "DATASET_REPOS",
    "FORBIDDEN_AGENT_FIELDS",
    "AgentTask",
    "Instance",
    "load_dataset_rows",
    "load_instances",
    "parse_instance",
    "require_frozen_subset",
    "resolve_instances",
    "select_instance_ids",
    "to_agent_task",
]
