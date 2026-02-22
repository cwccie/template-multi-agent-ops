"""Base agent class with lifecycle management and message processing."""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from enum import Enum
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


class AgentState(str, Enum):
    """Agent lifecycle states."""

    INIT = "init"
    READY = "ready"
    BUSY = "busy"
    IDLE = "idle"
    SHUTDOWN = "shutdown"


# Valid state transitions
_TRANSITIONS: dict[AgentState, set[AgentState]] = {
    AgentState.INIT: {AgentState.READY, AgentState.SHUTDOWN},
    AgentState.READY: {AgentState.BUSY, AgentState.IDLE, AgentState.SHUTDOWN},
    AgentState.BUSY: {AgentState.READY, AgentState.IDLE, AgentState.SHUTDOWN},
    AgentState.IDLE: {AgentState.READY, AgentState.BUSY, AgentState.SHUTDOWN},
    AgentState.SHUTDOWN: set(),
}


class BaseAgent:
    """Base agent with inbox queue and sequential message processing.

    Lifecycle: init -> ready -> busy -> idle -> shutdown
    """

    def __init__(
        self,
        name: str,
        capabilities: Optional[list[str]] = None,
        queue_size: int = 100,
    ) -> None:
        self.agent_id: str = str(uuid.uuid4())
        self.name: str = name
        self.capabilities: list[str] = capabilities or []
        self.state: AgentState = AgentState.INIT
        self.inbox: queue.Queue[Any] = queue.Queue(maxsize=queue_size)
        self._handler: Optional[Callable[..., Any]] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self.created_at: float = time.time()
        self.messages_processed: int = 0
        logger.info("Agent created: name=%s id=%s capabilities=%s", name, self.agent_id, self.capabilities)

    def _transition(self, target: AgentState) -> None:
        """Transition to a new state, enforcing valid transitions."""
        allowed = _TRANSITIONS.get(self.state, set())
        if target not in allowed:
            raise ValueError(f"Invalid transition: {self.state.value} -> {target.value}")
        old = self.state
        self.state = target
        logger.debug("Agent %s: %s -> %s", self.name, old.value, target.value)

    def set_handler(self, handler: Callable[..., Any]) -> None:
        """Set the message handler function."""
        self._handler = handler

    def start(self) -> None:
        """Start the agent, transitioning to READY and beginning message processing."""
        self._transition(AgentState.READY)
        self._stop_event.clear()
        self._worker_thread = threading.Thread(target=self._process_loop, daemon=True, name=f"agent-{self.name}")
        self._worker_thread.start()
        logger.info("Agent %s started", self.name)

    def stop(self) -> None:
        """Shutdown the agent gracefully."""
        self._transition(AgentState.SHUTDOWN)
        self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=5.0)
        logger.info("Agent %s stopped (processed %d messages)", self.name, self.messages_processed)

    def send(self, message: Any) -> None:
        """Put a message into the agent inbox."""
        if self.state == AgentState.SHUTDOWN:
            raise RuntimeError(f"Agent {self.name} is shut down")
        try:
            self.inbox.put_nowait(message)
        except queue.Full:
            logger.warning("Agent %s inbox full, message dropped", self.name)
            raise

    def _process_loop(self) -> None:
        """Internal loop: pull messages from inbox and process sequentially."""
        while not self._stop_event.is_set():
            try:
                message = self.inbox.get(timeout=0.1)
            except queue.Empty:
                if self.state == AgentState.BUSY:
                    self._transition(AgentState.IDLE)
                continue

            if self.state in (AgentState.READY, AgentState.IDLE):
                self._transition(AgentState.BUSY)

            try:
                if self._handler:
                    self._handler(message)
                self.messages_processed += 1
            except Exception:
                logger.exception("Agent %s error processing message", self.name)

    def health(self) -> dict[str, Any]:
        """Return agent health information."""
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "state": self.state.value,
            "inbox_size": self.inbox.qsize(),
            "messages_processed": self.messages_processed,
            "uptime_seconds": round(time.time() - self.created_at, 2),
        }
