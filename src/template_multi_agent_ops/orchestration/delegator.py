"""Task delegation: select best agent and send TaskRequest."""

from __future__ import annotations

import logging
from typing import Any, Optional

from template_multi_agent_ops.agents.card import AgentCard
from template_multi_agent_ops.agents.registry import AgentRegistry
from template_multi_agent_ops.protocol.messages import Priority, TaskRequest

logger = logging.getLogger(__name__)


class AgentScore:
    """Score an agent for task assignment."""

    def __init__(self, card: AgentCard, capability_match: bool = False) -> None:
        self.card = card
        self.capability_match = capability_match
        self._score: float = 0.0

    def compute(self, performance_history: Optional[dict[str, float]] = None) -> float:
        """Compute a composite score for agent selection.

        Factors: capability match (required), health status, load estimate.
        """
        if not self.capability_match:
            self._score = -1.0
            return self._score

        score = 10.0

        # Health bonus
        health_scores = {"ready": 5.0, "idle": 4.0, "healthy": 5.0, "busy": 1.0}
        score += health_scores.get(self.card.health_status, 0.0)

        # Performance history bonus (average latency, lower is better)
        if performance_history:
            avg_latency = performance_history.get(self.card.agent_id, 0.0)
            if avg_latency > 0:
                score += max(0, 5.0 - avg_latency)

        self._score = score
        return self._score

    @property
    def score(self) -> float:
        return self._score


class Delegator:
    """Select the best agent for a subtask and create a TaskRequest.

    Selection criteria: capability match + health + historical performance.
    """

    def __init__(self, registry: AgentRegistry) -> None:
        self._registry = registry
        self._assignments: dict[str, str] = {}  # subtask_id -> agent_id
        self._performance: dict[str, float] = {}  # agent_id -> avg_latency
        self._delegation_count = 0

    def select_agent(self, capability: str) -> Optional[AgentCard]:
        """Find the best agent for a given capability."""
        candidates = self._registry.find_by_capability(capability)
        if not candidates:
            logger.warning("No agents found with capability: %s", capability)
            return None

        scored = []
        for card in candidates:
            agent_score = AgentScore(card, capability_match=True)
            agent_score.compute(self._performance)
            scored.append(agent_score)

        scored.sort(key=lambda s: s.score, reverse=True)
        best = scored[0]
        logger.debug("Selected agent %s (score=%.1f) for capability %s", best.card.name, best.score, capability)
        return best.card

    def delegate(
        self,
        from_agent: str,
        capability: str,
        task_type: str,
        payload: Optional[dict[str, Any]] = None,
        priority: Priority = Priority.NORMAL,
        subtask_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> Optional[TaskRequest]:
        """Create a TaskRequest for the best available agent.

        Returns None if no suitable agent is found.
        """
        card = self.select_agent(capability)
        if card is None:
            return None

        request = TaskRequest(
            from_agent=from_agent,
            to_agent=card.agent_id,
            task_type=task_type,
            payload=payload or {},
            priority=priority,
            conversation_id=conversation_id,
        )

        if subtask_id:
            self._assignments[subtask_id] = card.agent_id

        self._delegation_count += 1
        logger.info("Delegated %s to %s (agent %s)", task_type, card.name, card.agent_id[:8])
        return request

    def record_performance(self, agent_id: str, latency: float) -> None:
        """Record task latency for an agent (rolling average)."""
        current = self._performance.get(agent_id, 0.0)
        if current == 0.0:
            self._performance[agent_id] = latency
        else:
            self._performance[agent_id] = (current + latency) / 2.0

    def get_assignment(self, subtask_id: str) -> Optional[str]:
        """Get the agent_id assigned to a subtask."""
        return self._assignments.get(subtask_id)

    @property
    def delegation_count(self) -> int:
        return self._delegation_count
