"""Distributed tracing: span creation for agent interactions.

Compatible with OpenTelemetry span format concepts.
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class Span(BaseModel):
    """A tracing span representing a unit of work."""

    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    span_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    parent_span_id: Optional[str] = None
    operation: str
    service: str = ""
    attributes: dict[str, Any] = Field(default_factory=dict)
    start_time: float = Field(default_factory=time.time)
    end_time: Optional[float] = None
    status: str = "ok"
    events: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def duration_ms(self) -> float:
        """Duration in milliseconds."""
        end = self.end_time or time.time()
        return round((end - self.start_time) * 1000, 2)

    def finish(self, status: str = "ok") -> None:
        """Finish the span."""
        self.end_time = time.time()
        self.status = status

    def add_event(self, name: str, attributes: Optional[dict[str, Any]] = None) -> None:
        """Add a timestamped event to the span."""
        self.events.append({
            "name": name,
            "timestamp": time.time(),
            "attributes": attributes or {},
        })

    def set_attribute(self, key: str, value: Any) -> None:
        """Set a span attribute."""
        self.attributes[key] = value


class Tracer:
    """Create and manage distributed tracing spans.

    Span types: task_delegation, message_send, task_execution,
    capability_discovery. Supports parent-child relationships for
    tracking causality across agent interactions.
    """

    def __init__(self, service_name: str = "multi-agent-ops", enabled: bool = True) -> None:
        self.service_name = service_name
        self.enabled = enabled
        self._spans: list[Span] = []
        self._active_spans: dict[str, Span] = {}

    def start_span(
        self,
        operation: str,
        parent: Optional[Span] = None,
        attributes: Optional[dict[str, Any]] = None,
        trace_id: Optional[str] = None,
    ) -> Span:
        """Create and start a new span."""
        if not self.enabled:
            return Span(operation=operation, service=self.service_name)

        span = Span(
            operation=operation,
            service=self.service_name,
            attributes=attributes or {},
        )
        if trace_id:
            span.trace_id = trace_id
        if parent:
            span.parent_span_id = parent.span_id
            span.trace_id = parent.trace_id

        self._active_spans[span.span_id] = span
        logger.debug("Span started: %s (%s)", operation, span.span_id[:8])
        return span

    def finish_span(self, span: Span, status: str = "ok") -> None:
        """Finish a span and move it to the completed list."""
        span.finish(status)
        self._active_spans.pop(span.span_id, None)
        self._spans.append(span)
        logger.debug("Span finished: %s (%.1fms, %s)", span.operation, span.duration_ms, status)

    def get_trace(self, trace_id: str) -> list[Span]:
        """Get all spans belonging to a trace."""
        return [s for s in self._spans if s.trace_id == trace_id]

    def recent_spans(self, limit: int = 50) -> list[Span]:
        """Get the most recent completed spans."""
        return self._spans[-limit:]

    @property
    def active_span_count(self) -> int:
        return len(self._active_spans)

    @property
    def total_spans(self) -> int:
        return len(self._spans)

    def clear(self) -> None:
        """Clear all recorded spans."""
        self._spans.clear()
        self._active_spans.clear()
