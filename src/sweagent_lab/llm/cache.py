"""On-disk LLM response cache."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from sweagent_lab.llm.types import ChatMessage, LLMResponse


def canonical_cache_payload(
    *,
    model_id: str,
    temperature: float,
    max_output_tokens: int,
    messages: list[ChatMessage],
    tools: list[dict[str, object]] | None,
    tool_choice: str | dict[str, object] | None,
) -> dict[str, Any]:
    """Build the dict that is hashed for the cache key."""
    return {
        "model_id": model_id,
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
        "messages": [m.model_dump(mode="json") for m in messages],
        "tools": tools,
        "tool_choice": tool_choice,
    }


def cache_key(payload: dict[str, Any]) -> str:
    """Return sha256 hex of canonical JSON for ``payload``."""
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class DiskCache:
    """JSON file cache keyed by request hash."""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)

    def get(self, key: str) -> LLMResponse | None:
        path = self._path(key)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return LLMResponse.model_validate(data)

    def set(self, key: str, response: LLMResponse) -> None:
        path = self._path(key)
        tmp = path.with_suffix(".tmp")
        payload = response.model_dump(mode="json")
        tmp.write_text(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True),
            encoding="utf-8",
        )
        os.replace(tmp, path)

    def _path(self, key: str) -> Path:
        return self._root / f"{key}.json"
