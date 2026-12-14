"""Simple background worker (thread + queue; no Celery)."""

from __future__ import annotations

import logging
import queue
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field

from sweagent_lab.api.store import RunStore
from sweagent_lab.config.models import RuntimeConfig
from sweagent_lab.eval.runner import run_evaluation
from sweagent_lab.tracing.protocol import TraceRecorder

logger = logging.getLogger(__name__)


@dataclass
class BackgroundWorker:
    """Dequeues run_ids and executes ``run_evaluation`` off the request thread."""

    store: RunStore
    runtime: RuntimeConfig
    recorder_factory: Callable[[], TraceRecorder]
    _queue: queue.Queue[str | None] = field(default_factory=queue.Queue)
    _thread: threading.Thread | None = None
    _started: bool = False

    def start(self) -> None:
        if self._started:
            return
        self._thread = threading.Thread(target=self._loop, name="eval-worker", daemon=True)
        self._thread.start()
        self._started = True

    def stop(self) -> None:
        if not self._started:
            return
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout=30)
        self._started = False

    def enqueue(self, run_id: str) -> None:
        self._queue.put(run_id)

    def _loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                self._run_job(item)
            finally:
                self._queue.task_done()

    def _run_job(self, run_id: str) -> None:
        job = self.store.get(run_id)
        if job is None:
            logger.error("unknown run_id in worker queue: %s", run_id)
            return
        self.store.set_status(run_id, "running")
        try:
            recorder = self.recorder_factory()
            result = run_evaluation(
                job.experiment,
                self.runtime,
                recorder=recorder,
                mode=job.mode,
                instances_json=job.instances_json,
                max_workers=job.max_workers,
                run_id=run_id,
            )
            self.store.set_metrics(run_id, result.metrics)
        except Exception as exc:
            logger.exception("run %s failed", run_id)
            self.store.set_status(
                run_id,
                "failed",
                error=f"{exc}\n{traceback.format_exc()}",
            )
