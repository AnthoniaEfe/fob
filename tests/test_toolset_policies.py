"""P2-M1: least-privilege toolset policies."""

from __future__ import annotations

from pathlib import Path

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.agents.toolsets import (
    build_registry_for_role,
    path_allowed_for_tester,
    tools_for_role,
)
from sweagent_lab.agents.types import MULTI_AGENT_ROLES


def test_researcher_and_reviewer_have_no_edit_tools() -> None:
    for role in ("researcher", "reviewer", "planner"):
        names = tools_for_role(role, profile="least_privilege")
        assert "edit_file" not in names
        assert "create_file" not in names
        assert "submit" not in names


def test_developer_and_single_have_full_surface() -> None:
    for role in ("developer", "single"):
        names = tools_for_role(role, profile="least_privilege")
        assert "edit_file" in names
        assert "submit" in names


def test_tester_tools_and_write_paths() -> None:
    names = tools_for_role("tester", profile="least_privilege")
    assert "run_tests" in names
    assert "edit_file" in names
    assert "submit" not in names
    assert path_allowed_for_tester("tests/test_foo.py")
    assert path_allowed_for_tester("pkg/test_bar.py")
    assert not path_allowed_for_tester("pkg/module.py")


def test_build_registry_filters(tmp_path: Path) -> None:
    sb = FakeSandbox(tmp_path)
    sb.start(make_instance())
    reg = build_registry_for_role(sb, "researcher", profile="least_privilege")
    assert "read_file" in reg.names()
    assert "edit_file" not in reg.names()


def test_default_profile_is_full_for_all_roles() -> None:
    for role in MULTI_AGENT_ROLES:
        assert "edit_file" in tools_for_role(role, profile="default")
