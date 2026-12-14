"""Exponential backoff retry helper."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from sweagent_lab.llm.settings import LLMClientSettings

T = TypeVar("T")

Sleeper = Callable[[float], None]


class RetryableError(Exception):
    """Raised by transports to signal a retryable failure."""


def call_with_retry(
    fn: Callable[[], T],
    *,
    settings: LLMClientSettings,
    sleeper: Sleeper | None = None,
    is_retryable: Callable[[BaseException], bool] | None = None,
) -> T:
    """Call ``fn`` with exponential backoff on retryable errors.

    ``sleeper`` defaults to ``time.sleep``. Tests should inject a no-op or recorder.
    """
    import time

    sleep = sleeper or time.sleep
    retryable = is_retryable or _default_is_retryable
    attempt = 0
    while True:
        try:
            return fn()
        except BaseException as exc:
            if attempt >= settings.max_retries or not retryable(exc):
                raise
            delay = min(
                settings.backoff_cap_seconds,
                settings.backoff_base_seconds * (2**attempt),
            )
            sleep(delay)
            attempt += 1


def _default_is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, RetryableError):
        return True
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if "timeout" in name or "timeout" in text:
        return True
    if "rate" in text or "429" in text:
        return True
    if "500" in text or "502" in text or "503" in text or "504" in text:
        return True
    return False
