from __future__ import annotations

import asyncio
import itertools
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class _Job:
    priority: int
    order: int
    operation: Callable[[], Awaitable[Any]]
    future: asyncio.Future[Any]


class ProcessingQueue:
    """Premium-first async queue that keeps heavy parsing off Telegram handlers."""

    def __init__(self, workers: int = 2):
        self.workers = workers
        self._queue: asyncio.PriorityQueue[tuple[int, int, _Job | None]] = (
            asyncio.PriorityQueue()
        )
        self._counter = itertools.count()
        self._tasks: list[asyncio.Task[None]] = []

    async def start(self) -> None:
        if self._tasks:
            return
        self._tasks = [
            asyncio.create_task(self._worker(), name=f"processor-{index}")
            for index in range(self.workers)
        ]

    async def submit(
        self, operation: Callable[[], Awaitable[Any]], premium: bool
    ) -> Any:
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Any] = loop.create_future()
        job = _Job(0 if premium else 1, next(self._counter), operation, future)
        await self._queue.put((job.priority, job.order, job))
        return await future

    async def _worker(self) -> None:
        while True:
            _, _, job = await self._queue.get()
            try:
                if job is None:
                    return
                if job.future.cancelled():
                    continue
                try:
                    job.future.set_result(await job.operation())
                except Exception as exc:
                    job.future.set_exception(exc)
            finally:
                self._queue.task_done()

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()