"""Supervisor agent: monitor tasks, detect failures, retry/reassign, aggregate results."""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from template_multi_agent_ops.orchestration.planner import TaskPlan
from template_multi_agent_ops.protocol.messages import TaskStatus

logger = logging.getLogger(__name__)


class TaskTracker:
    """Track the execution state of a single subtask."""

    def __init__(self, subtask_id: str, agent_id: str, timeout: float = 300.0) -> None:
        self.subtask_id = subtask_id
        self.agent_id = agent_id
        self.status: TaskStatus = TaskStatus.PENDING
        self.start_time: float = time.time()
        self.end_time: Optional[float] = None
        self.timeout = timeout
        self.retries: int = 0
        self.max_retries: int = 3
        self.result: Optional[Any] = None
        self.error: Optional[str] = None

    @property
    def is_timed_out(self) -> bool:
        """Check if the task has exceeded its timeout."""
        if self.status not in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS):
            return False
        return (time.time() - self.start_time) > self.timeout

    @property
    def can_retry(self) -> bool:
        """Check if the task can be retried."""
        return self.retries < self.max_retries

    @property
    def duration(self) -> float:
        """Elapsed time in seconds."""
        end = self.end_time or time.time()
        return round(end - self.start_time, 3)

    def mark_completed(self, result: Any = None) -> None:
        self.status = TaskStatus.COMPLETED
        self.end_time = time.time()
        self.result = result

    def mark_failed(self, error: str = "") -> None:
        self.status = TaskStatus.FAILED
        self.end_time = time.time()
        self.error = error

    def mark_in_progress(self) -> None:
        self.status = TaskStatus.IN_PROGRESS

    def reset_for_retry(self) -> None:
        self.retries += 1
        self.status = TaskStatus.PENDING
        self.start_time = time.time()
        self.end_time = None
        self.result = None
        self.error = None


class Supervisor:
    """Monitor running tasks, detect failures, retry, and aggregate results.

    Works with a TaskPlan to track all subtasks.
    """

    def __init__(self, task_timeout: float = 300.0, max_retries: int = 3) -> None:
        self._trackers: dict[str, TaskTracker] = {}
        self._task_timeout = task_timeout
        self._max_retries = max_retries

    def track(self, subtask_id: str, agent_id: str) -> TaskTracker:
        """Start tracking a subtask assignment."""
        tracker = TaskTracker(subtask_id, agent_id, timeout=self._task_timeout)
        tracker.max_retries = self._max_retries
        self._trackers[subtask_id] = tracker
        logger.debug("Tracking subtask %s on agent %s", subtask_id[:8], agent_id[:8])
        return tracker

    def report_completed(self, subtask_id: str, result: Any = None) -> None:
        """Report that a subtask completed successfully."""
        tracker = self._trackers.get(subtask_id)
        if tracker:
            tracker.mark_completed(result)
            logger.info("SubTask %s completed (%.1fs)", subtask_id[:8], tracker.duration)

    def report_failed(self, subtask_id: str, error: str = "") -> None:
        """Report that a subtask failed."""
        tracker = self._trackers.get(subtask_id)
        if tracker:
            tracker.mark_failed(error)
            logger.warning("SubTask %s failed: %s", subtask_id[:8], error)

    def check_timeouts(self) -> list[str]:
        """Check for timed-out tasks. Returns list of timed-out subtask IDs."""
        timed_out = []
        for sid, tracker in self._trackers.items():
            if tracker.is_timed_out:
                tracker.mark_failed("timeout")
                timed_out.append(sid)
                logger.warning("SubTask %s timed out (%.1fs)", sid[:8], tracker.duration)
        return timed_out

    def get_retryable(self) -> list[str]:
        """Return subtask IDs that failed but can be retried."""
        return [
            sid
            for sid, t in self._trackers.items()
            if t.status == TaskStatus.FAILED and t.can_retry
        ]

    def retry(self, subtask_id: str) -> bool:
        """Reset a failed subtask for retry."""
        tracker = self._trackers.get(subtask_id)
        if tracker and tracker.can_retry:
            tracker.reset_for_retry()
            logger.info("SubTask %s reset for retry (attempt %d)", subtask_id[:8], tracker.retries)
            return True
        return False

    def aggregate_results(self, plan: TaskPlan) -> dict[str, Any]:
        """Aggregate results from all tracked subtasks into a summary."""
        results: dict[str, Any] = {
            "plan_id": plan.plan_id,
            "status": "completed" if plan.is_complete else ("failed" if plan.is_failed else "in_progress"),
            "subtask_results": {},
            "errors": {},
        }
        for st in plan.subtasks:
            tracker = self._trackers.get(st.subtask_id)
            if tracker:
                if tracker.status == TaskStatus.COMPLETED:
                    results["subtask_results"][st.task_type] = tracker.result
                elif tracker.status == TaskStatus.FAILED:
                    results["errors"][st.task_type] = tracker.error
        return results

    @property
    def active_count(self) -> int:
        """Number of currently active (non-terminal) tracked tasks."""
        return sum(
            1
            for t in self._trackers.values()
            if t.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)
        )

    def summary(self) -> dict[str, int]:
        """Summary counts by status."""
        counts: dict[str, int] = {}
        for t in self._trackers.values():
            key = t.status.value
            counts[key] = counts.get(key, 0) + 1
        return counts
