"""Agent Card for discovery metadata, compatible with A2A Agent Card concept."""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class AgentCard(BaseModel):
    """Discovery metadata for an agent.

    Follows the A2A Agent Card spec concept: agents advertise their
    identity, capabilities, endpoints, and health so peers can discover
    and delegate work to them.
    """

    agent_id: str
    name: str
    description: str = ""
    capabilities: list[str] = Field(default_factory=list)
    endpoints: dict[str, str] = Field(default_factory=dict)
    version: str = "0.1.0"
    health_status: str = "unknown"
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: float = Field(default_factory=time.time)

    def supports(self, capability: str) -> bool:
        """Check if this agent supports a given capability."""
        return capability in self.capabilities

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return self.model_dump_json(indent=2)

    @classmethod
    def from_json(cls, data: str) -> AgentCard:
        """Deserialize from JSON string."""
        return cls.model_validate_json(data)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return self.model_dump()

    def update_health(self, status: str, detail: Optional[str] = None) -> None:
        """Update health status."""
        self.health_status = status
        if detail:
            self.metadata["health_detail"] = detail
        logger.debug("AgentCard %s health updated: %s", self.name, status)


def create_card_from_agent(agent: Any) -> AgentCard:
    """Create an AgentCard from a BaseAgent instance."""
    return AgentCard(
        agent_id=agent.agent_id,
        name=agent.name,
        capabilities=list(agent.capabilities),
        health_status=agent.state.value if hasattr(agent.state, "value") else str(agent.state),
    )
