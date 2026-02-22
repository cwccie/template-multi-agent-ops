"""Conversation management: track multi-turn agent interactions."""

from __future__ import annotations

import logging
import time
import uuid
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ConversationState(str, Enum):
    """States in the conversation state machine."""

    NEGOTIATING = "negotiating"
    DELEGATED = "delegated"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"


# Valid state transitions
_CONVERSATION_TRANSITIONS: dict[ConversationState, set[ConversationState]] = {
    ConversationState.NEGOTIATING: {ConversationState.DELEGATED, ConversationState.FAILED},
    ConversationState.DELEGATED: {ConversationState.EXECUTING, ConversationState.FAILED},
    ConversationState.EXECUTING: {ConversationState.COMPLETED, ConversationState.FAILED},
    ConversationState.COMPLETED: set(),
    ConversationState.FAILED: set(),
}


class ConversationMessage(BaseModel):
    """A single message within a conversation."""

    sender: str
    content: Any
    timestamp: float = Field(default_factory=time.time)


class Conversation(BaseModel):
    """Track a multi-turn interaction between agents."""

    conversation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    initiator: str
    participants: list[str] = Field(default_factory=list)
    state: ConversationState = ConversationState.NEGOTIATING
    messages: list[ConversationMessage] = Field(default_factory=list)
    task_type: str = ""
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    result: Optional[Any] = None
    error: Optional[str] = None

    def transition(self, target: ConversationState) -> None:
        """Transition the conversation to a new state."""
        allowed = _CONVERSATION_TRANSITIONS.get(self.state, set())
        if target not in allowed:
            raise ValueError(f"Invalid conversation transition: {self.state.value} -> {target.value}")
        old = self.state
        self.state = target
        self.updated_at = time.time()
        logger.debug("Conversation %s: %s -> %s", self.conversation_id[:8], old.value, target.value)

    def add_message(self, sender: str, content: Any) -> None:
        """Record a message in the conversation history."""
        self.messages.append(ConversationMessage(sender=sender, content=content))
        self.updated_at = time.time()
        if sender not in self.participants:
            self.participants.append(sender)

    def complete(self, result: Any) -> None:
        """Mark the conversation as completed with a result."""
        self.transition(ConversationState.COMPLETED)
        self.result = result

    def fail(self, error: str) -> None:
        """Mark the conversation as failed with an error."""
        self.transition(ConversationState.FAILED)
        self.error = error

    @property
    def is_terminal(self) -> bool:
        """Check if the conversation is in a terminal state."""
        return self.state in (ConversationState.COMPLETED, ConversationState.FAILED)

    @property
    def duration(self) -> float:
        """Duration in seconds from creation to last update."""
        return round(self.updated_at - self.created_at, 3)


class ConversationManager:
    """Manage multiple ongoing conversations."""

    def __init__(self) -> None:
        self._conversations: dict[str, Conversation] = {}

    def create(self, initiator: str, task_type: str = "") -> Conversation:
        """Create a new conversation."""
        conv = Conversation(initiator=initiator, task_type=task_type)
        conv.participants.append(initiator)
        self._conversations[conv.conversation_id] = conv
        logger.info("Conversation created: %s by %s", conv.conversation_id[:8], initiator)
        return conv

    def get(self, conversation_id: str) -> Optional[Conversation]:
        """Retrieve a conversation by ID."""
        return self._conversations.get(conversation_id)

    def active(self) -> list[Conversation]:
        """Return all non-terminal conversations."""
        return [c for c in self._conversations.values() if not c.is_terminal]

    def completed(self) -> list[Conversation]:
        """Return all completed conversations."""
        return [c for c in self._conversations.values() if c.state == ConversationState.COMPLETED]

    def all_conversations(self) -> list[Conversation]:
        """Return all conversations."""
        return list(self._conversations.values())

    @property
    def count(self) -> int:
        """Total number of tracked conversations."""
        return len(self._conversations)
