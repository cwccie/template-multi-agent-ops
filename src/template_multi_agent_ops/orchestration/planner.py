"""Task planner: decompose complex tasks into subtasks with dependency ordering."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class SubTask(BaseModel):
    """A decomposed subtask within a plan."""

    subtask_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    task_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    required_capability: str = ""
    depends_on: list[str] = Field(default_factory=list)
    assigned_agent: Optional[str] = None
    status: str = "pending"

    @property
    def is_ready(self) -> bool:
        """A subtask is ready if all dependencies are satisfied (empty)."""
        return len(self.depends_on) == 0


class TaskPlan(BaseModel):
    """A plan consisting of ordered subtasks forming a DAG."""

    plan_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    original_task_type: str
    subtasks: list[SubTask] = Field(default_factory=list)
    status: str = "pending"

    def ready_subtasks(self) -> list[SubTask]:
        """Return subtasks that have no unresolved dependencies."""
        completed_ids = {s.subtask_id for s in self.subtasks if s.status == "completed"}
        ready = []
        for st in self.subtasks:
            if st.status != "pending":
                continue
            if all(dep in completed_ids for dep in st.depends_on):
                ready.append(st)
        return ready

    def mark_completed(self, subtask_id: str) -> None:
        """Mark a subtask as completed."""
        for st in self.subtasks:
            if st.subtask_id == subtask_id:
                st.status = "completed"
                return
        raise ValueError(f"SubTask {subtask_id} not found in plan")

    def mark_failed(self, subtask_id: str) -> None:
        """Mark a subtask as failed."""
        for st in self.subtasks:
            if st.subtask_id == subtask_id:
                st.status = "failed"
                self.status = "failed"
                return
        raise ValueError(f"SubTask {subtask_id} not found in plan")

    @property
    def is_complete(self) -> bool:
        """True if all subtasks are completed."""
        return all(s.status == "completed" for s in self.subtasks)

    @property
    def is_failed(self) -> bool:
        """True if any subtask has failed."""
        return any(s.status == "failed" for s in self.subtasks)


class TaskPlanner:
    """Decompose complex tasks into subtasks with dependencies.

    Uses a simple rule-based approach: registered decomposition rules
    map task_types to lists of subtasks with dependency relationships.
    """

    def __init__(self) -> None:
        self._rules: dict[str, list[dict[str, Any]]] = {}

    def add_rule(self, task_type: str, subtask_defs: list[dict[str, Any]]) -> None:
        """Register a decomposition rule.

        Each subtask_def is a dict with keys:
          - task_type (str)
          - required_capability (str)
          - depends_on_indices (list[int]) - indices into the subtask_defs list
        """
        self._rules[task_type] = subtask_defs
        logger.info("Planner rule added: %s -> %d subtasks", task_type, len(subtask_defs))

    def plan(self, task_type: str, payload: Optional[dict[str, Any]] = None) -> TaskPlan:
        """Create a TaskPlan by decomposing a task_type.

        If no rule exists, creates a single-subtask plan.
        """
        payload = payload or {}
        task_plan = TaskPlan(original_task_type=task_type)

        rule = self._rules.get(task_type)
        if rule is None:
            # No decomposition rule: single subtask
            task_plan.subtasks.append(
                SubTask(task_type=task_type, payload=payload, required_capability=task_type)
            )
            logger.debug("No decomposition rule for %s, single subtask plan", task_type)
            return task_plan

        # Build subtasks with dependencies
        subtask_objects: list[SubTask] = []
        for defn in rule:
            st = SubTask(
                task_type=defn["task_type"],
                payload=dict(payload),
                required_capability=defn.get("required_capability", defn["task_type"]),
            )
            subtask_objects.append(st)

        # Resolve depends_on indices to IDs
        for i, defn in enumerate(rule):
            dep_indices = defn.get("depends_on_indices", [])
            subtask_objects[i].depends_on = [subtask_objects[j].subtask_id for j in dep_indices]

        task_plan.subtasks = subtask_objects
        logger.info("Plan created: %s -> %d subtasks", task_type, len(subtask_objects))
        return task_plan
