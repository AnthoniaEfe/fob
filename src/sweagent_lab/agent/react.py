"""ReAct single-agent baseline."""

from __future__ import annotations

import json
import time

from sweagent_lab.agent.context import compress_messages
from sweagent_lab.agent.prompts import load_system_prompt
from sweagent_lab.agent.types import AgentResult, AgentStep, TerminationReason
from sweagent_lab.config.models import BudgetConfig
from sweagent_lab.data.models import AgentTask
from sweagent_lab.llm.protocol import LLMClient
from sweagent_lab.llm.types import ChatMessage, LLMResponse, ToolCallRequest
from sweagent_lab.sandbox.protocol import Sandbox
from sweagent_lab.tools.limits import ToolLimits
from sweagent_lab.tools.protocol import ToolResult
from sweagent_lab.tools.registry import ToolRegistry
from sweagent_lab.tracing.protocol import DEFAULT_AGENT_ROLE, DEFAULT_GRAPH_NODE, TraceRecorder


class ReActAgent:
    """Think → tool call → observation loop with budget guards and submit exit."""

    def __init__(
        self,
        *,
        llm: LLMClient,
        sandbox: Sandbox,
        tools: ToolRegistry,
        budget: BudgetConfig,
        prompt_version: str = "react_v1",
        max_observation_chars: int = 8_000,
        malformed_tool_call_retries: int = 3,
        tool_limits: ToolLimits | None = None,
        recorder: TraceRecorder | None = None,
        run_instance_id: str | None = None,
        agent_role: str = DEFAULT_AGENT_ROLE,
        graph_node: str = DEFAULT_GRAPH_NODE,
    ) -> None:
        del tool_limits  # tools already constructed with limits; kept for API symmetry
        self._llm = llm
        self._sandbox = sandbox
        self._tools = tools
        self._budget = budget
        self._prompt_version = prompt_version
        self._max_observation_chars = max_observation_chars
        self._malformed_retries = malformed_tool_call_retries
        self._recorder = recorder
        self._run_instance_id = run_instance_id
        self._agent_role = agent_role
        self._graph_node = graph_node

    def run(self, task: AgentTask) -> AgentResult:
        """Run the agent until submit or a budget limit."""
        started = time.monotonic()
        trace: list[AgentStep] = []
        system = load_system_prompt(self._prompt_version)
        user_task = _format_task_message(task)
        messages: list[ChatMessage] = [
            ChatMessage(role="system", content=system),
            ChatMessage(role="user", content=user_task),
        ]
        total_cost = 0.0
        llm_calls = 0
        steps = 0
        malformed_streak = 0
        schemas = self._tools.list_schemas()

        try:
            while True:
                wall = time.monotonic() - started
                if steps >= self._budget.max_steps:
                    return self._finish(
                        task,
                        "max_steps",
                        steps,
                        llm_calls,
                        total_cost,
                        wall,
                        trace,
                    )
                if total_cost >= self._budget.max_usd:
                    return self._finish(
                        task,
                        "max_cost",
                        steps,
                        llm_calls,
                        total_cost,
                        wall,
                        trace,
                    )
                if wall >= self._budget.max_wall_seconds:
                    return self._finish(
                        task,
                        "max_wall_time",
                        steps,
                        llm_calls,
                        total_cost,
                        wall,
                        trace,
                    )

                context = compress_messages(
                    messages,
                    max_observation_chars=self._max_observation_chars,
                )
                response = self._llm.complete(context, tools=schemas)
                llm_calls += 1
                total_cost += response.cost_usd
                steps += 1
                messages.append(response.message)
                llm_detail = {
                    "cost_usd": response.cost_usd,
                    "cached": response.cached,
                    "tool_calls": [tc.model_dump() for tc in response.tool_calls],
                    "finish_reason": response.finish_reason,
                }
                trace.append(AgentStep(step_index=steps, kind="llm", detail=llm_detail))
                self._record_llm(steps, context, response)

                if not response.tool_calls:
                    malformed_streak += 1
                    messages.append(
                        ChatMessage(
                            role="user",
                            content=(
                                "Malformed response: you must call at least one tool. "
                                "Use tools to explore/edit, then call submit when done. "
                                f"(retry {malformed_streak}/{self._malformed_retries})"
                            ),
                        )
                    )
                    if malformed_streak >= self._malformed_retries:
                        return self._finish(
                            task,
                            "malformed_tool_calls",
                            steps,
                            llm_calls,
                            total_cost,
                            time.monotonic() - started,
                            trace,
                        )
                    continue

                for tool_call in response.tool_calls:
                    ok, observation, parsed_name, parsed_args = self._dispatch_tool_call(tool_call)
                    if not ok and parsed_name is None:
                        malformed_streak += 1
                        messages.append(
                            ChatMessage(
                                role="tool",
                                tool_call_id=tool_call.id,
                                content=observation,
                            )
                        )
                        tool_detail = {"error": observation, "malformed": True}
                        trace.append(AgentStep(step_index=steps, kind="tool", detail=tool_detail))
                        self._record_tool(
                            steps,
                            tool_name=tool_call.name,
                            arguments={},
                            ok=False,
                            output=observation,
                            error=observation,
                        )
                        if malformed_streak >= self._malformed_retries:
                            return self._finish(
                                task,
                                "malformed_tool_calls",
                                steps,
                                llm_calls,
                                total_cost,
                                time.monotonic() - started,
                                trace,
                            )
                        continue

                    malformed_streak = 0
                    messages.append(
                        ChatMessage(
                            role="tool",
                            tool_call_id=tool_call.id,
                            name=parsed_name,
                            content=observation,
                        )
                    )
                    trace.append(
                        AgentStep(
                            step_index=steps,
                            kind="tool",
                            detail={"name": parsed_name, "ok": ok},
                        )
                    )
                    self._record_tool(
                        steps,
                        tool_name=parsed_name or tool_call.name,
                        arguments=parsed_args,
                        ok=ok,
                        output=observation,
                        error=None if ok else observation,
                    )
                    if parsed_name == "submit":
                        return self._finish(
                            task,
                            "submit",
                            steps,
                            llm_calls,
                            total_cost,
                            time.monotonic() - started,
                            trace,
                        )
        except Exception as exc:
            return AgentResult(
                instance_id=task.instance_id,
                termination_reason="error",
                patch=_safe_diff(self._sandbox),
                steps=steps,
                llm_calls=llm_calls,
                total_cost_usd=total_cost,
                wall_seconds=time.monotonic() - started,
                trace=trace,
                error=str(exc),
            )

    def _dispatch_tool_call(
        self, tool_call: ToolCallRequest
    ) -> tuple[bool, str, str | None, dict[str, object]]:
        """Run one tool call.

        Returns (ok, observation, tool_name_or_none_if_malformed, parsed_args).
        """
        name = tool_call.name
        try:
            args = _parse_arguments(tool_call.arguments)
        except ValueError as exc:
            return False, f"Malformed tool arguments for {name!r}: {exc}", None, {}
        if name not in self._tools.names():
            return False, f"Unknown tool: {name}", None, args
        result: ToolResult = self._tools.run(name, args)
        if result.ok:
            text = result.output
        else:
            text = result.error or result.output or "tool failed"
            if result.output and result.error:
                text = f"{result.error}\n{result.output}"
        return result.ok, text, name, args

    def _record_llm(
        self,
        step_index: int,
        messages: list[ChatMessage],
        response: LLMResponse,
    ) -> None:
        if self._recorder is None or self._run_instance_id is None:
            return
        self._recorder.record_step(
            self._run_instance_id,
            step_index,
            "llm",
            {
                "cost_usd": response.cost_usd,
                "cached": response.cached,
                "finish_reason": response.finish_reason,
            },
            agent_role=self._agent_role,
            graph_node=self._graph_node,
        )
        self._recorder.record_llm_call(
            self._run_instance_id,
            step_index,
            messages=messages,
            response_content=response.message.content,
            tool_calls=[tc.model_dump(mode="json") for tc in response.tool_calls],
            usage=response.usage,
            cost_usd=response.cost_usd,
            finish_reason=response.finish_reason,
            latency_ms=response.latency_ms,
            cached=response.cached,
            agent_role=self._agent_role,
            graph_node=self._graph_node,
        )

    def _record_tool(
        self,
        step_index: int,
        *,
        tool_name: str,
        arguments: dict[str, object],
        ok: bool,
        output: str,
        error: str | None,
    ) -> None:
        if self._recorder is None or self._run_instance_id is None:
            return
        self._recorder.record_step(
            self._run_instance_id,
            step_index,
            "tool",
            {"name": tool_name, "ok": ok},
            agent_role=self._agent_role,
            graph_node=self._graph_node,
        )
        self._recorder.record_tool_call(
            self._run_instance_id,
            step_index,
            tool_name=tool_name,
            arguments=dict(arguments),
            ok=ok,
            output=output,
            error=error,
            agent_role=self._agent_role,
            graph_node=self._graph_node,
        )

    def _finish(
        self,
        task: AgentTask,
        reason: TerminationReason,
        steps: int,
        llm_calls: int,
        total_cost: float,
        wall: float,
        trace: list[AgentStep],
    ) -> AgentResult:
        return AgentResult(
            instance_id=task.instance_id,
            termination_reason=reason,
            patch=_safe_diff(self._sandbox),
            steps=steps,
            llm_calls=llm_calls,
            total_cost_usd=total_cost,
            wall_seconds=wall,
            trace=trace,
        )


def _format_task_message(task: AgentTask) -> str:
    return (
        f"instance_id: {task.instance_id}\n"
        f"repo: {task.repo}\n"
        f"base_commit: {task.base_commit}\n\n"
        f"problem_statement:\n{task.problem_statement}\n"
    )


def _parse_arguments(raw: str) -> dict[str, object]:
    if not raw or not raw.strip():
        return {}
    try:
        loaded: object = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"arguments are not valid JSON: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("arguments must be a JSON object")
    result: dict[str, object] = {}
    for key, value in loaded.items():
        if not isinstance(key, str):
            raise ValueError("argument keys must be strings")
        result[key] = value
    return result


def _safe_diff(sandbox: Sandbox) -> str:
    try:
        return sandbox.get_diff()
    except Exception:
        return ""
