"""Conversation context helpers: preserve the task, truncate old observations."""

from __future__ import annotations

from sweagent_lab.llm.types import ChatMessage
from sweagent_lab.tools.limits import TRUNCATION_MARKER

# Marker used when shrinking old tool observations (never applied to system/task).
OBS_TRUNCATION_MARKER = TRUNCATION_MARKER


def truncate_observation(text: str, *, max_chars: int) -> str:
    """Truncate a single observation string with an explicit marker."""
    if max_chars < 1 or len(text) <= max_chars:
        return text
    if len(OBS_TRUNCATION_MARKER) >= max_chars:
        return OBS_TRUNCATION_MARKER[:max_chars]
    keep = max_chars - len(OBS_TRUNCATION_MARKER)
    return text[:keep] + OBS_TRUNCATION_MARKER


def compress_messages(
    messages: list[ChatMessage],
    *,
    max_observation_chars: int,
    keep_recent_observations: int = 4,
) -> list[ChatMessage]:
    """Return a copy where older tool observations are truncated.

    Never drops or mutates the system message (index 0) or the initial user
    task message (index 1). Only ``role=tool`` contents older than the most
    recent ``keep_recent_observations`` tool messages are truncated.
    """
    if len(messages) < 2:
        return list(messages)

    tool_indices = [i for i, m in enumerate(messages) if m.role == "tool"]
    protected = set(tool_indices[-keep_recent_observations:]) if tool_indices else set()

    out: list[ChatMessage] = []
    for index, message in enumerate(messages):
        if index < 2:
            out.append(message)
            continue
        if message.role == "tool" and index not in protected and message.content:
            out.append(
                message.model_copy(
                    update={
                        "content": truncate_observation(
                            message.content, max_chars=max_observation_chars
                        )
                    }
                )
            )
        else:
            out.append(message)
    return out
