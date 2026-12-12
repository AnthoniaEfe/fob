"""Prove AgentTask never carries gold patch, tests, or hints."""

import json
from pathlib import Path

from sweagent_lab.data.loader import load_rows_from_json, parse_instance
from sweagent_lab.data.models import FORBIDDEN_AGENT_FIELDS, to_agent_task

FIXTURES = Path(__file__).parent / "fixtures"
INSTANCES = FIXTURES / "instances_min.json"

ALLOWED_KEYS = frozenset({"instance_id", "repo", "base_commit", "problem_statement"})

GOLD_MARKERS = (
    "GOLD_PATCH_UNIQUE_TOKEN_alpha",
    "GOLD_PATCH_UNIQUE_TOKEN_delta",
    "GOLD_TEST_PATCH_UNIQUE_TOKEN_beta",
    "GOLD_TEST_PATCH_UNIQUE_TOKEN_epsilon",
    "GOLD_HINTS_UNIQUE_TOKEN_gamma",
    "GOLD_HINTS_UNIQUE_TOKEN_zeta",
    "tests/test_widget.py::test_empty_list",
    "tests/test_gadget.py::test_none",
)


def test_agent_task_keys_are_exactly_allowed_set() -> None:
    rows = load_rows_from_json(INSTANCES)
    for row in rows:
        task = to_agent_task(parse_instance(row))
        dumped = task.model_dump()
        assert set(dumped) == ALLOWED_KEYS
        assert FORBIDDEN_AGENT_FIELDS.isdisjoint(dumped)


def test_agent_task_serialization_has_no_gold_content() -> None:
    rows = load_rows_from_json(INSTANCES)
    for row in rows:
        instance = parse_instance(row)
        assert instance.patch
        assert instance.test_patch
        assert instance.hints_text
        assert instance.FAIL_TO_PASS
        assert instance.PASS_TO_PASS

        task = to_agent_task(instance)
        payload = json.dumps(task.model_dump(mode="json"), sort_keys=True)
        for marker in GOLD_MARKERS:
            assert marker not in payload
        for field_name in FORBIDDEN_AGENT_FIELDS:
            assert field_name not in payload
            assert field_name not in task.model_dump()


def test_to_agent_task_preserves_visible_fields() -> None:
    instance = parse_instance(load_rows_from_json(INSTANCES)[0])
    task = to_agent_task(instance)
    assert task.instance_id == instance.instance_id
    assert task.repo == instance.repo
    assert task.base_commit == instance.base_commit
    assert task.problem_statement == instance.problem_statement
