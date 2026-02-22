"""Agent registry: register, deregister, discover by capability, health tracking."""

from __future__ import annotations

import logging
import threading
from typing import Optional

from template_multi_agent_ops.agents.card import AgentCard

logger = logging.getLogger(__name__)


class AgentRegistry:
    """Central registry for agent discovery and health tracking.

    Thread-safe. Agents register their AgentCard; peers query by
    capability or agent_id.
    """

    def __init__(self) -> None:
        self._agents: dict[str, AgentCard] = {}
        self._lock = threading.Lock()

    def register(self, card: AgentCard) -> None:
        """Register an agent card."""
        with self._lock:
            self._agents[card.agent_id] = card
        logger.info("Registered agent: %s (%s)", card.name, card.agent_id)

    def deregister(self, agent_id: str) -> Optional[AgentCard]:
        """Remove an agent from the registry."""
        with self._lock:
            card = self._agents.pop(agent_id, None)
        if card:
            logger.info("Deregistered agent: %s (%s)", card.name, agent_id)
        return card

    def get(self, agent_id: str) -> Optional[AgentCard]:
        """Get an agent card by ID."""
        with self._lock:
            return self._agents.get(agent_id)

    def find_by_capability(self, capability: str) -> list[AgentCard]:
        """Find all agents that support a given capability."""
        with self._lock:
            return [c for c in self._agents.values() if c.supports(capability)]

    def find_by_name(self, name: str) -> Optional[AgentCard]:
        """Find an agent by name (first match)."""
        with self._lock:
            for card in self._agents.values():
                if card.name == name:
                    return card
        return None

    def all_agents(self) -> list[AgentCard]:
        """Return all registered agent cards."""
        with self._lock:
            return list(self._agents.values())

    def healthy_agents(self) -> list[AgentCard]:
        """Return agents with healthy status."""
        with self._lock:
            return [c for c in self._agents.values() if c.health_status in ("ready", "idle", "healthy")]

    def update_health(self, agent_id: str, status: str) -> None:
        """Update an agent health status in the registry."""
        with self._lock:
            card = self._agents.get(agent_id)
            if card:
                card.update_health(status)

    @property
    def count(self) -> int:
        """Number of registered agents."""
        with self._lock:
            return len(self._agents)

    def summary(self) -> dict[str, int]:
        """Return a summary of agents by health status."""
        with self._lock:
            counts: dict[str, int] = {}
            for card in self._agents.values():
                counts[card.health_status] = counts.get(card.health_status, 0) + 1
            return counts
