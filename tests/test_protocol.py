"""Tests for protocol: messages, router, conversation."""

from __future__ import annotations

import pytest

from template_multi_agent_ops.agents.card import AgentCard
from template_multi_agent_ops.agents.registry import AgentRegistry
from template_multi_agent_ops.protocol.conversation import (
    Conversation,
    ConversationManager,
    ConversationState,
)
from template_multi_agent_ops.protocol.messages import (
    Priority,
    TaskRequest,
    TaskResponse,
    TaskStatus,
)
from template_multi_agent_ops.protocol.router import MessageRouter


class TestMessages:
    """Tests for message types."""

    def test_task_request_creation(self) -> None:
        req = TaskRequest(
            from_agent="planner",
            to_agent="scanner",
            task_type="network_scan",
            payload={"target": "192.168.1.0/24"},
            priority=Priority.HIGH,
        )
        assert req.from_agent == "planner"
        assert req.to_agent == "scanner"
        assert req.priority == Priority.HIGH
        assert req.priority_value() == 2

    def test_task_request_json_roundtrip(self) -> None:
        req = TaskRequest(
            from_agent="a",
            to_agent="b",
            task_type="scan",
        )
        json_str = req.model_dump_json()
        restored = TaskRequest.model_validate_json(json_str)
        assert restored.message_id == req.message_id
        assert restored.task_type == "scan"

    def test_task_response(self) -> None:
        resp = TaskResponse(
            request_id="req-1",
            from_agent="scanner",
            to_agent="planner",
            status=TaskStatus.COMPLETED,
            result={"hosts": 5},
        )
        assert resp.status == TaskStatus.COMPLETED
        assert resp.result == {"hosts": 5}

    def test_priority_ordering(self) -> None:
        low = TaskRequest(from_agent="a", to_agent="b", task_type="t", priority=Priority.LOW)
        high = TaskRequest(from_agent="a", to_agent="b", task_type="t", priority=Priority.HIGH)
        assert low.priority_value() < high.priority_value()


class TestMessageRouter:
    """Tests for message routing."""

    def _setup_registry(self) -> AgentRegistry:
        reg = AgentRegistry()
        reg.register(AgentCard(agent_id="scanner-1", name="scanner-1", capabilities=["scan", "report"]))
        reg.register(AgentCard(agent_id="scanner-2", name="scanner-2", capabilities=["scan"]))
        reg.register(AgentCard(agent_id="analyzer", name="analyzer", capabilities=["analyze"]))
        return reg

    def test_direct_route(self) -> None:
        reg = self._setup_registry()
        router = MessageRouter(reg)
        req = TaskRequest(from_agent="planner", to_agent="scanner-1", task_type="scan")
        assert router.route_direct(req) is True
        assert router.pending_count == 1

    def test_direct_route_by_name(self) -> None:
        reg = self._setup_registry()
        router = MessageRouter(reg)
        req = TaskRequest(from_agent="planner", to_agent="scanner-1", task_type="scan")
        assert router.route_direct(req) is True

    def test_direct_route_not_found(self) -> None:
        reg = self._setup_registry()
        router = MessageRouter(reg)
        req = TaskRequest(from_agent="planner", to_agent="nonexistent", task_type="scan")
        assert router.route_direct(req) is False

    def test_broadcast_route(self) -> None:
        reg = self._setup_registry()
        router = MessageRouter(reg)
        req = TaskRequest(from_agent="planner", to_agent="", task_type="scan")
        targets = router.route_broadcast("scan", req)
        assert len(targets) == 2
        assert "scanner-1" in targets
        assert "scanner-2" in targets

    def test_priority_queue_ordering(self) -> None:
        reg = self._setup_registry()
        router = MessageRouter(reg)
        low = TaskRequest(from_agent="a", to_agent="scanner-1", task_type="scan", priority=Priority.LOW)
        high = TaskRequest(from_agent="a", to_agent="scanner-1", task_type="scan", priority=Priority.CRITICAL)
        router.route_direct(low)
        router.route_direct(high)
        msg = router.next_message(timeout=0.1)
        assert msg is not None
        assert msg.priority == Priority.CRITICAL


class TestConversation:
    """Tests for conversation state machine."""

    def test_conversation_creation(self) -> None:
        conv = Conversation(initiator="planner")
        assert conv.state == ConversationState.NEGOTIATING
        assert conv.initiator == "planner"
        assert not conv.is_terminal

    def test_valid_transitions(self) -> None:
        conv = Conversation(initiator="planner")
        conv.transition(ConversationState.DELEGATED)
        assert conv.state == ConversationState.DELEGATED
        conv.transition(ConversationState.EXECUTING)
        assert conv.state == ConversationState.EXECUTING
        conv.transition(ConversationState.COMPLETED)
        assert conv.state == ConversationState.COMPLETED
        assert conv.is_terminal

    def test_invalid_transition_raises(self) -> None:
        conv = Conversation(initiator="planner")
        with pytest.raises(ValueError, match="Invalid conversation transition"):
            conv.transition(ConversationState.EXECUTING)

    def test_conversation_fail_from_any_active_state(self) -> None:
        for start_state in [ConversationState.NEGOTIATING, ConversationState.DELEGATED, ConversationState.EXECUTING]:
            conv = Conversation(initiator="p", state=ConversationState.NEGOTIATING)
            if start_state == ConversationState.DELEGATED:
                conv.transition(ConversationState.DELEGATED)
            elif start_state == ConversationState.EXECUTING:
                conv.transition(ConversationState.DELEGATED)
                conv.transition(ConversationState.EXECUTING)
            conv.fail("something went wrong")
            assert conv.state == ConversationState.FAILED
            assert conv.error == "something went wrong"

    def test_add_message(self) -> None:
        conv = Conversation(initiator="planner")
        conv.add_message("planner", {"type": "request"})
        conv.add_message("scanner", {"type": "response"})
        assert len(conv.messages) == 2
        assert "scanner" in conv.participants

    def test_conversation_duration(self) -> None:
        conv = Conversation(initiator="p")
        assert conv.duration >= 0.0

    def test_conversation_manager(self) -> None:
        mgr = ConversationManager()
        c1 = mgr.create("planner", task_type="scan")
        mgr.create("planner", task_type="analyze")
        assert mgr.count == 2
        assert len(mgr.active()) == 2

        # Must transition through the full state machine
        c1.transition(ConversationState.DELEGATED)
        c1.transition(ConversationState.EXECUTING)
        c1.complete({"result": "done"})
        assert len(mgr.active()) == 1
        assert len(mgr.completed()) == 1
