"""Create -> poll -> terminal job execution with progress callbacks."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable

from .contract import ContractClient, JobTimeoutError, TaskFailedError, TaskKind, TaskStatus

ProgressCallback = Callable[[TaskStatus], Awaitable[None]]


class JobRunner:
    """Polls a BYO task until it is terminal.

    Polling backs off from ``poll_interval`` to ``poll_max_interval``. The
    timeout is client-side only: the generation keeps running on the server and
    the caller can resume with the task id.
    """

    def __init__(
        self,
        client: ContractClient,
        *,
        poll_interval: float = 1.0,
        poll_max_interval: float = 5.0,
        timeout: float = 900.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._poll_interval = poll_interval
        self._poll_max_interval = max(poll_interval, poll_max_interval)
        self._timeout = timeout
        self._sleep = sleep
        self._clock = clock

    async def run(
        self,
        kind: TaskKind,
        create: Awaitable[str],
        *,
        on_progress: ProgressCallback | None = None,
        timeout: float | None = None,
    ) -> TaskStatus:
        task_id = await create
        return await self.wait(
            kind,
            task_id,
            on_progress=on_progress,
            timeout=timeout,
        )

    async def wait(
        self,
        kind: TaskKind,
        task_id: str,
        *,
        on_progress: ProgressCallback | None = None,
        timeout: float | None = None,
    ) -> TaskStatus:
        deadline = self._clock() + (self._timeout if timeout is None else timeout)
        interval = self._poll_interval
        last_status: TaskStatus | None = None
        while True:
            status = await self._client.task_status(kind, task_id)
            last_status = status
            if on_progress is not None:
                await on_progress(status)
            if status.state == "failed":
                raise TaskFailedError(status)
            if status.state == "success":
                return status

            remaining = deadline - self._clock()
            if remaining <= 0:
                raise JobTimeoutError(task_id, kind, last_status)
            await self._sleep(min(interval, remaining))
            interval = min(interval * 1.5, self._poll_max_interval)
