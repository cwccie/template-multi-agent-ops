"""Message router: route messages between agents based on capability matching."""

from __future__ import annotations

import logging
import queue
import threading
from typing import Any, Optional

from template_multi_agent_ops.agents.registry import AgentRegistry
from template_multi_agent_ops.protocol.messages import TaskRequest

logger = logging.getLogger(__name__)


class _PriorityItem:
    """Wrapper for priority queue ordering."""

    def __init__(self, priority: int, sequence: int, item: Any) -> None:
        self.priority = priority
        self.sequence = sequence
        self.item = item

    def __lt__(self, other: _PriorityItem) -> bool:
        if self.priority != other.priority:
            return self.priority > other.priority  # Higher priority first
        return self.sequence < other.sequence  # FIFO within same priority


class MessageRouter:
    """Route messages between agents.

    Supports direct routing (to a specific agent) and broadcast
    (to all agents with matching capabilities). Uses a priority queue
    for ordered dispatch.
    """

    def __init__(self, registry: AgentRegistry) -> None:
        self._registry = registry
        self._queue: queue.PriorityQueue[_PriorityItem] = queue.PriorityQueue()
        self._sequence = 0
        self._lock = threading.Lock()
        self._route_count = 0

    def route_direct(self, request: TaskRequest) -> bool:
        """Route a message directly to the specified agent.

        Returns True if the target agent was found, False otherwise.
        """
        card = self._registry.get(request.to_agent)
        if card is None:
            card = self._registry.find_by_name(request.to_agent)

        if card is None:
            logger.warning("Direct route failed: agent %s not found", request.to_agent)
            return False

        self._enqueue(request)
        self._route_count += 1
        logger.debug("Routed direct: %s -> %s (%s)", request.from_agent, request.to_agent, request.task_type)
        return True

    def route_broadcast(self, task_type: str, request: TaskRequest) -> list[str]:
        """Route a message to all agents capable of handling the task_type.

        Returns list of agent IDs that the message was routed to.
        """
        capable = self._registry.find_by_capability(task_type)
        targets: list[str] = []
        for card in capable:
            routed = TaskRequest(
                from_agent=request.from_agent,
                to_agent=card.agent_id,
                task_type=request.task_type,
                payload=request.payload,
                priority=request.priority,
                deadline=request.deadline,
                conversation_id=request.conversation_id,
                parent_task_id=request.parent_task_id,
            )
            self._enqueue(routed)
            targets.append(card.agent_id)
            self._route_count += 1

        logger.debug("Broadcast %s to %d agents", task_type, len(targets))
        return targets

    def _enqueue(self, request: TaskRequest) -> None:
        """Add a request to the priority queue."""
        with self._lock:
            self._sequence += 1
            item = _PriorityItem(request.priority_value(), self._sequence, request)
            self._queue.put(item)

    def next_message(self, timeout: Optional[float] = None) -> Optional[TaskRequest]:
        """Get the next message from the queue (highest priority first)."""
        try:
            item = self._queue.get(timeout=timeout)
            return item.item
        except queue.Empty:
            return None

    @property
    def pending_count(self) -> int:
        """Number of messages waiting in the queue."""
        return self._queue.qsize()

    @property
    def total_routed(self) -> int:
        """Total messages routed since creation."""
        return self._route_count
