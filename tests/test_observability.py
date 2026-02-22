"""Tests for observability: tracer, metrics, dashboard."""

from __future__ import annotations

from template_multi_agent_ops.agents.card import AgentCard
from template_multi_agent_ops.agents.registry import AgentRegistry
from template_multi_agent_ops.observability.dashboard import Dashboard
from template_multi_agent_ops.observability.metrics import AgentMetrics, SystemMetrics
from template_multi_agent_ops.observability.tracer import Span, Tracer


class TestTracer:
    """Tests for distributed tracing."""

    def test_span_creation(self) -> None:
        tracer = Tracer(service_name="test")
        span = tracer.start_span("task_delegation", attributes={"agent": "scanner"})
        assert span.operation == "task_delegation"
        assert span.service == "test"
        assert tracer.active_span_count == 1

    def test_span_finish(self) -> None:
        tracer = Tracer(service_name="test")
        span = tracer.start_span("message_send")
        tracer.finish_span(span, status="ok")
        assert span.end_time is not None
        assert span.duration_ms > 0
        assert tracer.active_span_count == 0
        assert tracer.total_spans == 1

    def test_parent_child_spans(self) -> None:
        tracer = Tracer()
        parent = tracer.start_span("task_execution")
        child = tracer.start_span("capability_discovery", parent=parent)
        assert child.parent_span_id == parent.span_id
        assert child.trace_id == parent.trace_id

    def test_get_trace(self) -> None:
        tracer = Tracer()
        parent = tracer.start_span("root")
        child = tracer.start_span("child", parent=parent)
        tracer.finish_span(parent)
        tracer.finish_span(child)
        trace = tracer.get_trace(parent.trace_id)
        assert len(trace) == 2

    def test_disabled_tracer(self) -> None:
        tracer = Tracer(enabled=False)
        span = tracer.start_span("noop")
        assert span.operation == "noop"
        # Disabled tracer does not track spans internally
        assert tracer.active_span_count == 0

    def test_span_events(self) -> None:
        span = Span(operation="test")
        span.add_event("retry", {"attempt": 2})
        assert len(span.events) == 1
        assert span.events[0]["name"] == "retry"


class TestMetrics:
    """Tests for metrics collection."""

    def test_agent_metrics(self) -> None:
        metrics = AgentMetrics("agent-1", "scanner")
        metrics.record_completion(1.5)
        metrics.record_completion(2.5)
        metrics.record_failure()
        assert metrics.tasks_completed == 2
        assert metrics.tasks_failed == 1
        assert metrics.avg_latency == 2.0
        assert metrics.success_rate > 0

    def test_system_metrics(self) -> None:
        sys_metrics = SystemMetrics()
        sys_metrics.register_agent("a1", "scanner")
        sys_metrics.register_agent("a2", "analyzer")
        sys_metrics.record_task_completion("a1", 1.0)
        sys_metrics.record_task_failure("a2")
        assert sys_metrics.active_agents == 2
        assert sys_metrics.total_tasks == 2
        assert sys_metrics.total_completed == 1
        assert sys_metrics.total_failed == 1

    def test_system_metrics_summary(self) -> None:
        sys_metrics = SystemMetrics()
        sys_metrics.register_agent("a1", "scanner")
        summary = sys_metrics.summary()
        assert "active_agents" in summary
        assert "total_tasks" in summary
        assert "throughput_tps" in summary


class TestDashboard:
    """Tests for dashboard data generation."""

    def _setup(self) -> tuple[AgentRegistry, SystemMetrics, Tracer, Dashboard]:
        reg = AgentRegistry()
        reg.register(AgentCard(agent_id="a1", name="scanner", capabilities=["scan"], health_status="ready"))
        reg.register(AgentCard(agent_id="a2", name="analyzer", capabilities=["analyze"], health_status="ready"))
        metrics = SystemMetrics()
        metrics.register_agent("a1", "scanner")
        metrics.register_agent("a2", "analyzer")
        tracer = Tracer()
        dash = Dashboard(reg, metrics, tracer)
        return reg, metrics, tracer, dash

    def test_agent_topology(self) -> None:
        _, _, _, dash = self._setup()
        topo = dash.agent_topology()
        assert topo["agent_count"] == 2
        assert len(topo["nodes"]) == 2

    def test_communication_edges(self) -> None:
        _, _, _, dash = self._setup()
        dash.record_communication("a1", "a2", latency=0.5)
        dash.record_communication("a1", "a2", latency=1.5)
        topo = dash.agent_topology()
        assert topo["edge_count"] == 1
        edge = topo["edges"][0]
        assert edge["message_count"] == 2
        assert edge["avg_latency"] == 1.0

    def test_bottleneck_detection(self) -> None:
        _, metrics, _, dash = self._setup()
        # Make a1 slow
        for _ in range(5):
            metrics.record_task_completion("a1", 10.0)
        bottlenecks = dash.detect_bottlenecks(latency_threshold=5.0)
        assert len(bottlenecks) == 1
        assert bottlenecks[0]["agent_name"] == "scanner"

    def test_system_overview(self) -> None:
        _, _, _, dash = self._setup()
        overview = dash.system_overview()
        assert "system_metrics" in overview
        assert "topology" in overview
        assert "bottlenecks" in overview
