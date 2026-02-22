"""Dashboard data: agent topology, task flow, bottleneck detection."""

from __future__ import annotations

import logging
from typing import Any

from template_multi_agent_ops.agents.registry import AgentRegistry
from template_multi_agent_ops.observability.metrics import SystemMetrics
from template_multi_agent_ops.observability.tracer import Tracer

logger = logging.getLogger(__name__)


class CommunicationEdge:
    """Represents communication between two agents."""

    def __init__(self, from_agent: str, to_agent: str) -> None:
        self.from_agent = from_agent
        self.to_agent = to_agent
        self.message_count: int = 0
        self.total_latency: float = 0.0

    def record(self, latency: float = 0.0) -> None:
        self.message_count += 1
        self.total_latency += latency

    @property
    def avg_latency(self) -> float:
        if self.message_count == 0:
            return 0.0
        return round(self.total_latency / self.message_count, 3)

    def to_dict(self) -> dict[str, Any]:
        return {
            "from": self.from_agent,
            "to": self.to_agent,
            "message_count": self.message_count,
            "avg_latency": self.avg_latency,
        }


class Dashboard:
    """Generate dashboard data for visualization.

    Provides agent topology, task flow data, and bottleneck detection.
    """

    def __init__(
        self,
        registry: AgentRegistry,
        metrics: SystemMetrics,
        tracer: Tracer,
    ) -> None:
        self._registry = registry
        self._metrics = metrics
        self._tracer = tracer
        self._edges: dict[str, CommunicationEdge] = {}

    def record_communication(self, from_agent: str, to_agent: str, latency: float = 0.0) -> None:
        """Record a communication event between two agents."""
        key = f"{from_agent}->{to_agent}"
        if key not in self._edges:
            self._edges[key] = CommunicationEdge(from_agent, to_agent)
        self._edges[key].record(latency)

    def agent_topology(self) -> dict[str, Any]:
        """Generate agent topology data: nodes and edges."""
        nodes = []
        for card in self._registry.all_agents():
            agent_metrics = self._metrics.get_agent_metrics(card.agent_id)
            nodes.append({
                "id": card.agent_id,
                "name": card.name,
                "capabilities": card.capabilities,
                "health": card.health_status,
                "metrics": agent_metrics.to_dict() if agent_metrics else None,
            })

        edges = [e.to_dict() for e in self._edges.values()]

        return {
            "nodes": nodes,
            "edges": edges,
            "agent_count": len(nodes),
            "edge_count": len(edges),
        }

    def task_flow(self, limit: int = 20) -> list[dict[str, Any]]:
        """Generate task flow visualization data from recent spans."""
        spans = self._tracer.recent_spans(limit)
        flow = []
        for span in spans:
            flow.append({
                "trace_id": span.trace_id,
                "span_id": span.span_id,
                "parent_span_id": span.parent_span_id,
                "operation": span.operation,
                "service": span.service,
                "duration_ms": span.duration_ms,
                "status": span.status,
                "attributes": span.attributes,
            })
        return flow

    def detect_bottlenecks(self, latency_threshold: float = 5.0, queue_threshold: int = 50) -> list[dict[str, Any]]:
        """Detect bottleneck agents based on latency and queue depth.

        Args:
            latency_threshold: Average latency in seconds above which an agent is flagged.
            queue_threshold: Queue depth above which an agent is flagged.
        """
        bottlenecks = []
        for agent_data in self._metrics.all_agent_metrics():
            issues = []
            if agent_data["avg_latency"] > latency_threshold:
                issues.append(f"high_latency ({agent_data['avg_latency']}s)")
            if agent_data["queue_depth"] > queue_threshold:
                issues.append(f"deep_queue ({agent_data['queue_depth']})")
            if agent_data["success_rate"] < 50.0 and agent_data["tasks_completed"] + agent_data["tasks_failed"] > 0:
                issues.append(f"low_success_rate ({agent_data['success_rate']}%)")

            if issues:
                bottlenecks.append({
                    "agent_id": agent_data["agent_id"],
                    "agent_name": agent_data["agent_name"],
                    "issues": issues,
                })
        return bottlenecks

    def system_overview(self) -> dict[str, Any]:
        """Complete system overview combining all dashboard data."""
        return {
            "system_metrics": self._metrics.summary(),
            "topology": self.agent_topology(),
            "bottlenecks": self.detect_bottlenecks(),
            "recent_traces": len(self._tracer.recent_spans(50)),
            "active_spans": self._tracer.active_span_count,
        }
