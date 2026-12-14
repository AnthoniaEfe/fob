"""Ensure tools never consult gold tests / patches / hints."""

from __future__ import annotations

import ast
from pathlib import Path

from fake_sandbox import FakeSandbox, make_instance
from sweagent_lab.tools.factory import build_default_registry
from sweagent_lab.tools.impl import shell as shell_mod
from sweagent_lab.tools.limits import ToolLimits

TOOLS_ROOT = Path(__file__).resolve().parents[1] / "src" / "sweagent_lab" / "tools"

FORBIDDEN_NAMES = frozenset(
    {
        "FAIL_TO_PASS",
        "PASS_TO_PASS",
        "hints_text",
        "test_patch",
        "Instance",
    }
)


def _docstring_nodes(tree: ast.AST) -> set[ast.AST]:
    docs: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
            ):
                docs.add(node.body[0].value)
    return docs


def test_tool_sources_do_not_reference_forbidden_fields() -> None:
    for path in TOOLS_ROOT.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        doc_nodes = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if node in doc_nodes:
                continue
            if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
                raise AssertionError(f"{path} references forbidden name {node.id}")
            if isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_NAMES:
                raise AssertionError(f"{path} references forbidden attribute {node.attr}")
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value in FORBIDDEN_NAMES
            ):
                raise AssertionError(f"{path} has forbidden string constant {node.value!r}")


def test_run_tests_uses_only_agent_command(tmp_path: Path) -> None:
    sandbox = FakeSandbox(tmp_path)
    sandbox.start(make_instance())
    registry = build_default_registry(sandbox, ToolLimits())
    result = registry.run("run_tests", {"command": "python -c 'print(123)'", "timeout": 10})
    assert result.ok
    assert "123" in result.output
    assert "FAIL_TO_PASS" not in result.output
    assert "PASS_TO_PASS" not in result.output


def test_run_tests_docstring_forbids_gold_lists() -> None:
    doc = shell_mod.RunTestsTool.__doc__ or ""
    assert "FAIL_TO_PASS" in doc
    assert "PASS_TO_PASS" in doc
