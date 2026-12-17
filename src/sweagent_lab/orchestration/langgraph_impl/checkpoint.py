"""Checkpointer factories (MemorySaver for tests; Postgres for services)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any


def memory_checkpointer() -> Any:
    """In-memory checkpointer for unit tests / CI (no Postgres required)."""
    from langgraph.checkpoint.memory import MemorySaver

    return MemorySaver()


@contextmanager
def postgres_checkpointer(connection_string: str) -> Iterator[Any]:
    """Yield a Postgres checkpointer for resumable eval runs.

    ``connection_string`` is a psycopg-style URL
    (e.g. ``postgresql://user:pass@localhost:5432/db``).
    Caller must keep the context open for the duration of graph use.
    """
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(connection_string) as saver:
        saver.setup()
        yield saver
