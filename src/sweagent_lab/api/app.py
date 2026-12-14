"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI

from sweagent_lab.api.routes import router
from sweagent_lab.api.store import RunStore
from sweagent_lab.api.worker import BackgroundWorker
from sweagent_lab.config.loader import load_runtime
from sweagent_lab.config.models import RuntimeConfig
from sweagent_lab.db.session import create_engine_from_url, create_session_factory, init_db
from sweagent_lab.tracing.jsonl import JsonlTraceRecorder
from sweagent_lab.tracing.postgres import PostgresTraceRecorder
from sweagent_lab.tracing.protocol import TraceRecorder


def _jsonl_recorder_factory(runtime: RuntimeConfig) -> Callable[[], TraceRecorder]:
    shared = JsonlTraceRecorder(runtime.output_dir / "_api_traces")
    return lambda: shared


def _sql_recorder_factory(runtime: RuntimeConfig) -> Callable[[], TraceRecorder]:
    engine = create_engine_from_url(runtime.database_url)
    if runtime.database_url.startswith("sqlite"):
        init_db(engine)
    sessions = create_session_factory(engine)
    shared = PostgresTraceRecorder(sessions)
    return lambda: shared


def create_app(
    *,
    runtime: RuntimeConfig | None = None,
    store: RunStore | None = None,
    recorder_factory: Callable[[], TraceRecorder] | None = None,
    worker: BackgroundWorker | None = None,
    start_worker: bool = True,
) -> FastAPI:
    """Build the API app with injectable dependencies for tests."""
    runtime = runtime or load_runtime()
    store = store or RunStore()
    recorder_factory = recorder_factory or _jsonl_recorder_factory(runtime)
    worker = worker or BackgroundWorker(
        store=store,
        runtime=runtime,
        recorder_factory=recorder_factory,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if start_worker:
            worker.start()
        try:
            yield
        finally:
            if start_worker:
                worker.stop()

    app = FastAPI(
        title="sweagent-lab",
        version="0.1.0",
        description="Submit and inspect SWE-bench baseline evaluation runs.",
        lifespan=lifespan,
    )
    app.state.runtime = runtime
    app.state.store = store
    app.state.recorder_factory = recorder_factory
    app.state.worker = worker
    app.include_router(router)
    return app


def create_production_app() -> FastAPI:
    """Entrypoint for uvicorn: ``sweagent_lab.api.app:create_production_app``."""
    runtime = load_runtime()
    if runtime.database_url.startswith("postgresql"):
        return create_app(runtime=runtime, recorder_factory=_sql_recorder_factory(runtime))
    return create_app(runtime=runtime)
