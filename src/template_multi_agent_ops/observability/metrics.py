"""Agent and system metrics collection."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)


class AgentMetrics:
    """Metrics for a single agent."""

    def __init__(self, agent_id: str, agent_name: str = "") -> None:
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.tasks_completed: int = 0
        self.tasks_failed: int = 0
        self.total_latency: float = 0.0
        self.queue_depth: int = 0
        self.start_time: float = time.time()
        self._lock = threading.Lock()

    def record_completion(self, latency: float) -> None:
        """Record a successful task completion."""
        with self._lock:
            self.tasks_completed += 1
            self.total_latency += latency

    def record_failure(self) -> None:
        """Record a task failure."""
        with self._lock:
            self.tasks_failed += 1

    def update_queue_depth(self, depth: int) -> None:
        """Update the current queue depth."""
        with self._lock:
            self.queue_depth = depth

    @property
    def avg_latency(self) -> float:
        """Average task latency in seconds."""
        with self._lock:
            if self.tasks_completed == 0:
                return 0.0
            return round(self.total_latency / self.tasks_completed, 3)

    @property
    def uptime(self) -> float:
        """Uptime in seconds."""
        return round(time.time() - self.start_time, 2)

    @property
    def total_tasks(self) -> int:
        return self.tasks_completed + self.tasks_failed

    @property
    def success_rate(self) -> float:
        """Success rate as a percentage."""
        total = self.total_tasks
        if total == 0:
            return 0.0
        return round((self.tasks_completed / total) * 100, 1)

    def to_dict(self) -> dict[str, Any]:
        """Serialize metrics to dictionary."""
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "tasks_completed": self.tasks_completed,
            "tasks_failed": self.tasks_failed,
            "avg_latency": self.avg_latency,
            "success_rate": self.success_rate,
            "queue_depth": self.queue_depth,
            "uptime": self.uptime,
        }


class SystemMetrics:
    """Aggregate system-wide metrics across all agents."""

    def __init__(self) -> None:
        self._agents: dict[str, AgentMetrics] = {}
        self._lock = threading.Lock()
        self._start_time = time.time()

    def register_agent(self, agent_id: str, agent_name: str = "") -> AgentMetrics:
        """Register an agent for metrics tracking."""
        with self._lock:
            metrics = AgentMetrics(agent_id, agent_name)
            self._agents[agent_id] = metrics
            return metrics

    def get_agent_metrics(self, agent_id: str) -> AgentMetrics | None:
        """Get metrics for a specific agent."""
        with self._lock:
            return self._agents.get(agent_id)

    def record_task_completion(self, agent_id: str, latency: float) -> None:
        """Record a task completion for an agent."""
        with self._lock:
            metrics = self._agents.get(agent_id)
        if metrics:
            metrics.record_completion(latency)

    def record_task_failure(self, agent_id: str) -> None:
        """Record a task failure for an agent."""
        with self._lock:
            metrics = self._agents.get(agent_id)
        if metrics:
            metrics.record_failure()

    @property
    def active_agents(self) -> int:
        """Number of registered agents."""
        with self._lock:
            return len(self._agents)

    @property
    def total_tasks(self) -> int:
        """Total tasks across all agents."""
        with self._lock:
            return sum(m.total_tasks for m in self._agents.values())

    @property
    def total_completed(self) -> int:
        with self._lock:
            return sum(m.tasks_completed for m in self._agents.values())

    @property
    def total_failed(self) -> int:
        with self._lock:
            return sum(m.tasks_failed for m in self._agents.values())

    @property
    def throughput(self) -> float:
        """Tasks per second since system start."""
        elapsed = time.time() - self._start_time
        if elapsed <= 0:
            return 0.0
        return round(self.total_tasks / elapsed, 3)

    def summary(self) -> dict[str, Any]:
        """System-wide metrics summary."""
        return {
            "active_agents": self.active_agents,
            "total_tasks": self.total_tasks,
            "total_completed": self.total_completed,
            "total_failed": self.total_failed,
            "throughput_tps": self.throughput,
            "uptime": round(time.time() - self._start_time, 2),
        }

    def all_agent_metrics(self) -> list[dict[str, Any]]:
        """Get metrics for all agents."""
        with self._lock:
            return [m.to_dict() for m in self._agents.values()]
