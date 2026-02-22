"""Agent topology definition from YAML configuration."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class AgentDefinition(BaseModel):
    """Definition of an agent from topology config."""

    name: str
    capabilities: list[str] = Field(default_factory=list)
    description: str = ""
    queue_size: int = 100
    endpoints: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class TopologyConfig(BaseModel):
    """Complete topology configuration."""

    agents: list[AgentDefinition] = Field(default_factory=list)
    communication_patterns: list[dict[str, Any]] = Field(default_factory=list)

    @classmethod
    def from_yaml(cls, path: str | Path) -> TopologyConfig:
        """Load topology from a YAML file."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Topology file not found: {path}")

        with open(path) as f:
            data = yaml.safe_load(f)

        if data is None:
            return cls()

        agents = []
        for agent_data in data.get("agents", []):
            agents.append(AgentDefinition(**agent_data))

        return cls(
            agents=agents,
            communication_patterns=data.get("communication_patterns", []),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TopologyConfig:
        """Load topology from a dictionary."""
        agents = []
        for agent_data in data.get("agents", []):
            agents.append(AgentDefinition(**agent_data))
        return cls(
            agents=agents,
            communication_patterns=data.get("communication_patterns", []),
        )

    def to_yaml(self, path: str | Path) -> None:
        """Write topology to a YAML file."""
        path = Path(path)
        data: dict[str, Any] = {
            "agents": [a.model_dump() for a in self.agents],
        }
        if self.communication_patterns:
            data["communication_patterns"] = self.communication_patterns

        with open(path, "w") as f:
            yaml.safe_dump(data, f, default_flow_style=False)

        logger.info("Topology written to %s", path)

    def get_agent(self, name: str) -> Optional[AgentDefinition]:
        """Find an agent definition by name."""
        for agent in self.agents:
            if agent.name == name:
                return agent
        return None

    def all_capabilities(self) -> set[str]:
        """Return all unique capabilities across all agents."""
        caps: set[str] = set()
        for agent in self.agents:
            caps.update(agent.capabilities)
        return caps
