"""Tests for agent framework: lifecycle, card, registry."""

from __future__ import annotations

import queue
import time

import pytest

from template_multi_agent_ops.agents.base import AgentState, BaseAgent
from template_multi_agent_ops.agents.card import AgentCard, create_card_from_agent
from template_multi_agent_ops.agents.registry import AgentRegistry


class TestBaseAgent:
    """Tests for BaseAgent lifecycle and message processing."""

    def test_agent_creation(self) -> None:
        agent = BaseAgent(name="test-agent", capabilities=["scan", "report"])
        assert agent.name == "test-agent"
        assert agent.capabilities == ["scan", "report"]
        assert agent.state == AgentState.INIT
        assert agent.messages_processed == 0

    def test_agent_start_transitions_to_ready(self) -> None:
        agent = BaseAgent(name="test-agent")
        agent.start()
        assert agent.state in (AgentState.READY, AgentState.IDLE)
        agent.stop()

    def test_agent_stop_transitions_to_shutdown(self) -> None:
        agent = BaseAgent(name="test-agent")
        agent.start()
        agent.stop()
        assert agent.state == AgentState.SHUTDOWN

    def test_agent_processes_messages(self) -> None:
        results: list[str] = []
        agent = BaseAgent(name="processor")
        agent.set_handler(lambda msg: results.append(msg))
        agent.start()
        agent.send("hello")
        agent.send("world")
        time.sleep(0.3)
        agent.stop()
        assert results == ["hello", "world"]
        assert agent.messages_processed == 2

    def test_agent_send_after_shutdown_raises(self) -> None:
        agent = BaseAgent(name="test-agent")
        agent.start()
        agent.stop()
        with pytest.raises(RuntimeError):
            agent.send("message")

    def test_agent_invalid_transition_raises(self) -> None:
        agent = BaseAgent(name="test-agent")
        with pytest.raises(ValueError, match="Invalid transition"):
            agent._transition(AgentState.BUSY)

    def test_agent_health(self) -> None:
        agent = BaseAgent(name="test-agent", capabilities=["scan"])
        health = agent.health()
        assert health["name"] == "test-agent"
        assert health["state"] == "init"
        assert health["messages_processed"] == 0
        assert "uptime_seconds" in health

    def test_agent_inbox_full_raises(self) -> None:
        agent = BaseAgent(name="small-queue", queue_size=1)
        agent.start()
        agent.send("first")
        with pytest.raises(queue.Full):
            agent.send("second")
        agent.stop()


class TestAgentCard:
    """Tests for AgentCard discovery metadata."""

    def test_card_creation(self) -> None:
        card = AgentCard(
            agent_id="agent-1",
            name="scanner",
            capabilities=["network_scan", "port_scan"],
            version="1.0.0",
        )
        assert card.name == "scanner"
        assert card.supports("network_scan")
        assert not card.supports("threat_analysis")

    def test_card_json_roundtrip(self) -> None:
        card = AgentCard(
            agent_id="agent-1",
            name="scanner",
            capabilities=["scan"],
            description="A scanner agent",
        )
        json_str = card.to_json()
        restored = AgentCard.from_json(json_str)
        assert restored.name == card.name
        assert restored.agent_id == card.agent_id
        assert restored.capabilities == card.capabilities

    def test_card_from_agent(self) -> None:
        agent = BaseAgent(name="my-agent", capabilities=["analyze"])
        card = create_card_from_agent(agent)
        assert card.agent_id == agent.agent_id
        assert card.name == "my-agent"
        assert card.capabilities == ["analyze"]

    def test_card_update_health(self) -> None:
        card = AgentCard(agent_id="a1", name="test")
        card.update_health("healthy", detail="all checks passed")
        assert card.health_status == "healthy"
        assert card.metadata["health_detail"] == "all checks passed"


class TestAgentRegistry:
    """Tests for AgentRegistry."""

    def _make_card(self, name: str, capabilities: list[str], health: str = "ready") -> AgentCard:
        return AgentCard(
            agent_id=f"id-{name}",
            name=name,
            capabilities=capabilities,
            health_status=health,
        )

    def test_register_and_get(self) -> None:
        reg = AgentRegistry()
        card = self._make_card("scanner", ["scan"])
        reg.register(card)
        assert reg.get("id-scanner") is card
        assert reg.count == 1

    def test_deregister(self) -> None:
        reg = AgentRegistry()
        card = self._make_card("scanner", ["scan"])
        reg.register(card)
        removed = reg.deregister("id-scanner")
        assert removed is card
        assert reg.count == 0

    def test_find_by_capability(self) -> None:
        reg = AgentRegistry()
        reg.register(self._make_card("scanner", ["scan", "report"]))
        reg.register(self._make_card("analyzer", ["analyze", "report"]))
        reg.register(self._make_card("monitor", ["monitor"]))

        reporters = reg.find_by_capability("report")
        assert len(reporters) == 2
        names = {c.name for c in reporters}
        assert names == {"scanner", "analyzer"}

    def test_find_by_name(self) -> None:
        reg = AgentRegistry()
        reg.register(self._make_card("scanner", ["scan"]))
        found = reg.find_by_name("scanner")
        assert found is not None
        assert found.name == "scanner"
        assert reg.find_by_name("nonexistent") is None

    def test_healthy_agents(self) -> None:
        reg = AgentRegistry()
        reg.register(self._make_card("a", ["scan"], health="ready"))
        reg.register(self._make_card("b", ["scan"], health="shutdown"))
        reg.register(self._make_card("c", ["scan"], health="idle"))
        healthy = reg.healthy_agents()
        assert len(healthy) == 2

    def test_summary(self) -> None:
        reg = AgentRegistry()
        reg.register(self._make_card("a", [], health="ready"))
        reg.register(self._make_card("b", [], health="ready"))
        reg.register(self._make_card("c", [], health="busy"))
        summary = reg.summary()
        assert summary["ready"] == 2
        assert summary["busy"] == 1
