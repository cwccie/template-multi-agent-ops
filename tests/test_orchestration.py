"""Tests for orchestration: planner, delegator, supervisor."""

from __future__ import annotations

import pytest

from template_multi_agent_ops.agents.card import AgentCard
from template_multi_agent_ops.agents.registry import AgentRegistry
from template_multi_agent_ops.orchestration.delegator import Delegator
from template_multi_agent_ops.orchestration.planner import TaskPlanner
from template_multi_agent_ops.orchestration.supervisor import Supervisor
from template_multi_agent_ops.protocol.messages import Priority


class TestTaskPlanner:
    """Tests for task decomposition."""

    def test_single_task_no_rule(self) -> None:
        planner = TaskPlanner()
        plan = planner.plan("simple_scan", {"target": "host1"})
        assert len(plan.subtasks) == 1
        assert plan.subtasks[0].task_type == "simple_scan"

    def test_multi_step_decomposition(self) -> None:
        planner = TaskPlanner()
        planner.add_rule("security_audit", [
            {"task_type": "network_scan", "required_capability": "scan"},
            {"task_type": "vulnerability_check", "required_capability": "vuln_scan", "depends_on_indices": [0]},
            {"task_type": "report_generation", "required_capability": "report", "depends_on_indices": [0, 1]},
        ])
        plan = planner.plan("security_audit")
        assert len(plan.subtasks) == 3

        ready = plan.ready_subtasks()
        assert len(ready) == 1
        assert ready[0].task_type == "network_scan"

    def test_plan_mark_completed_advances_dag(self) -> None:
        planner = TaskPlanner()
        planner.add_rule("audit", [
            {"task_type": "scan"},
            {"task_type": "analyze", "depends_on_indices": [0]},
        ])
        plan = planner.plan("audit")
        ready = plan.ready_subtasks()
        assert len(ready) == 1

        plan.mark_completed(ready[0].subtask_id)
        ready2 = plan.ready_subtasks()
        assert len(ready2) == 1
        assert ready2[0].task_type == "analyze"

    def test_plan_completion_detection(self) -> None:
        planner = TaskPlanner()
        plan = planner.plan("simple")
        assert not plan.is_complete
        plan.mark_completed(plan.subtasks[0].subtask_id)
        assert plan.is_complete

    def test_plan_failure_detection(self) -> None:
        planner = TaskPlanner()
        plan = planner.plan("simple")
        plan.mark_failed(plan.subtasks[0].subtask_id)
        assert plan.is_failed


class TestDelegator:
    """Tests for task delegation."""

    def _setup(self) -> tuple[AgentRegistry, Delegator]:
        reg = AgentRegistry()
        reg.register(AgentCard(
            agent_id="scanner-1", name="scanner-1",
            capabilities=["scan", "report"], health_status="ready",
        ))
        reg.register(AgentCard(
            agent_id="scanner-2", name="scanner-2",
            capabilities=["scan"], health_status="idle",
        ))
        reg.register(AgentCard(
            agent_id="analyzer", name="analyzer",
            capabilities=["analyze"], health_status="ready",
        ))
        return reg, Delegator(reg)

    def test_select_agent_by_capability(self) -> None:
        _, delegator = self._setup()
        card = delegator.select_agent("analyze")
        assert card is not None
        assert card.name == "analyzer"

    def test_select_agent_no_match(self) -> None:
        _, delegator = self._setup()
        card = delegator.select_agent("nonexistent_capability")
        assert card is None

    def test_delegate_creates_request(self) -> None:
        _, delegator = self._setup()
        req = delegator.delegate(
            from_agent="planner",
            capability="scan",
            task_type="network_scan",
            payload={"target": "10.0.0.0/8"},
            priority=Priority.HIGH,
        )
        assert req is not None
        assert req.task_type == "network_scan"
        assert req.priority == Priority.HIGH
        assert delegator.delegation_count == 1

    def test_delegate_returns_none_if_no_agent(self) -> None:
        _, delegator = self._setup()
        req = delegator.delegate(
            from_agent="planner",
            capability="magic",
            task_type="impossible",
        )
        assert req is None

    def test_performance_recording(self) -> None:
        _, delegator = self._setup()
        delegator.record_performance("scanner-1", 2.0)
        delegator.record_performance("scanner-1", 4.0)
        # Rolling average: (2.0 + avg) / 2
        assert delegator._performance["scanner-1"] == pytest.approx(3.0)


class TestSupervisor:
    """Tests for task supervision."""

    def test_track_and_complete(self) -> None:
        sup = Supervisor(task_timeout=10.0)
        tracker = sup.track("sub-1", "agent-a")
        assert sup.active_count == 1
        sup.report_completed("sub-1", result={"data": "ok"})
        assert sup.active_count == 0
        assert tracker.result == {"data": "ok"}

    def test_track_and_fail(self) -> None:
        sup = Supervisor()
        sup.track("sub-1", "agent-a")
        sup.report_failed("sub-1", error="connection refused")
        summary = sup.summary()
        assert summary.get("failed", 0) == 1

    def test_timeout_detection(self) -> None:
        sup = Supervisor(task_timeout=0.01)
        sup.track("sub-1", "agent-a")
        import time
        time.sleep(0.02)
        timed_out = sup.check_timeouts()
        assert "sub-1" in timed_out

    def test_retry(self) -> None:
        sup = Supervisor(max_retries=2)
        sup.track("sub-1", "agent-a")
        sup.report_failed("sub-1", "error")
        retryable = sup.get_retryable()
        assert "sub-1" in retryable
        assert sup.retry("sub-1") is True
        assert sup.active_count == 1

    def test_max_retries_exhausted(self) -> None:
        sup = Supervisor(max_retries=1)
        sup.track("sub-1", "agent-a")
        sup.report_failed("sub-1", "error")
        assert sup.retry("sub-1") is True
        sup.report_failed("sub-1", "error again")
        assert sup.retry("sub-1") is False
