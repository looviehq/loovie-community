from __future__ import annotations

import pytest

from loovie_byo_mcp.contract import JobTimeoutError, TaskFailedError, TaskStatus
from loovie_byo_mcp.jobs import JobRunner


class _StubClient:
    def __init__(self, statuses: list[TaskStatus]) -> None:
        self.statuses = statuses
        self.calls: list[tuple[str, str]] = []

    async def task_status(self, kind: str, task_id: str) -> TaskStatus:
        self.calls.append((kind, task_id))
        if len(self.statuses) > 1:
            return self.statuses.pop(0)
        return self.statuses[0]


def status(state: str, progress: int | None = None, **extra) -> TaskStatus:
    return TaskStatus(taskId="task_1", state=state, progress=progress, **extra)


async def test_run_streams_progress_and_returns_success() -> None:
    client = _StubClient(
        [
            status("pending", 5),
            status("processing", 50, currentNode="KSampler"),
            status("success", 100, resultJson='{"resultUrls":["https://x/y.png"]}'),
        ]
    )
    seen: list[tuple[str, int | None]] = []

    async def on_progress(item: TaskStatus) -> None:
        seen.append((item.state, item.progress))

    runner = JobRunner(client, poll_interval=0, poll_max_interval=0, timeout=10)  # type: ignore[arg-type]
    result = await runner.run("images", _task_id(), on_progress=on_progress)

    assert result.state == "success"
    assert seen == [("pending", 5), ("processing", 50), ("success", 100)]
    assert client.calls == [("images", "task_1")] * 3


async def test_failed_task_raises() -> None:
    client = _StubClient([status("failed", failCode="EXECUTION_ERROR", failMsg="boom")])
    runner = JobRunner(client, timeout=10)  # type: ignore[arg-type]
    with pytest.raises(TaskFailedError) as info:
        await runner.wait("videos", "task_1")
    assert info.value.status.fail_code == "EXECUTION_ERROR"
    assert info.value.hint is not None


async def test_timeout_uses_backoff_and_fake_clock() -> None:
    client = _StubClient([status("processing", 10)])
    now = [0.0]
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    runner = JobRunner(
        client,  # type: ignore[arg-type]
        poll_interval=0.6,
        poll_max_interval=10.0,
        timeout=1.0,
        sleep=sleep,
        clock=lambda: now[0],
    )
    with pytest.raises(JobTimeoutError) as info:
        await runner.wait("music", "task_1")
    assert info.value.task_id == "task_1"
    assert slept == [0.6, pytest.approx(0.4)]
    assert len(client.calls) == 3


async def test_backoff_is_capped() -> None:
    client = _StubClient([status("processing", 10)])
    now = [0.0]
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    runner = JobRunner(
        client,  # type: ignore[arg-type]
        poll_interval=1.0,
        poll_max_interval=2.0,
        timeout=100.0,
        sleep=sleep,
        clock=lambda: now[0],
    )
    with pytest.raises(JobTimeoutError):
        await runner.wait("sfx", "task_1")

    # 1.0, 1.5, then capped at 2.0 until the deadline.
    assert slept[:3] == [1.0, 1.5, 2.0]
    assert all(value <= 2.0 for value in slept)


async def _task_id() -> str:
    return "task_1"
