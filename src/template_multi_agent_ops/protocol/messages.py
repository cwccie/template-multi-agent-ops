"""Message types for agent-to-agent communication."""

from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Priority(str, Enum):
    """Task priority levels."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class TaskStatus(str, Enum):
    """Task completion status."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class TaskRequest(BaseModel):
    """Request to perform a task, sent from one agent to another."""

    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    from_agent: str
    to_agent: str
    task_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    priority: Priority = Priority.NORMAL
    deadline: Optional[float] = None
    conversation_id: Optional[str] = None
    parent_task_id: Optional[str] = None
    created_at: float = Field(default_factory=time.time)

    def priority_value(self) -> int:
        """Numeric priority for queue ordering (higher = more urgent)."""
        mapping = {Priority.LOW: 0, Priority.NORMAL: 1, Priority.HIGH: 2, Priority.CRITICAL: 3}
        return mapping[self.priority]


class TaskResponse(BaseModel):
    """Response to a task request."""

    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    request_id: str
    from_agent: str
    to_agent: str
    status: TaskStatus
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    created_at: float = Field(default_factory=time.time)


class StatusUpdate(BaseModel):
    """Status update broadcast from an agent."""

    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    agent_id: str
    state: str
    progress: float = 0.0
    detail: str = ""
    created_at: float = Field(default_factory=time.time)


class DiscoveryRequest(BaseModel):
    """Request to discover agents by capability."""

    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    from_agent: str
    capabilities: list[str] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)


class DiscoveryResponse(BaseModel):
    """Response to a discovery request listing matching agents."""

    message_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    request_id: str
    agents: list[dict[str, Any]] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)
