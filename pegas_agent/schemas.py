"""Pydantic schemas for Pegas Bank intent analysis and task queue planning."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from pegas_agent.enums import (
    ActionRequired,
    AgentRole,
    AuthStatus,
    ConversationalAct,
    GateType,
    LanguageCode,
    TaskClass,
    TaskStatus,
    ToolStatus,
)
from pegas_agent.registry import get_registry

IntentId = str
TaskType = str


class IntentItem(BaseModel):
    """A single banking intent extracted from a caller utterance."""

    intent: IntentId
    notes: str | None = None

    @field_validator("intent")
    @classmethod
    def _validate_intent_id(cls, value: str) -> str:
        cleaned = (value or "").strip()
        valid = get_registry().valid_intent_ids()
        if cleaned not in valid:
            allowed = ", ".join(sorted(valid))
            raise ValueError(
                f"Unknown intent '{value}'. Supported intents: {allowed}."
            )
        return cleaned


class IntentAnalysis(BaseModel):
    """Structured analysis of a caller utterance (0, 1, or multiple intents)."""

    intents: list[IntentItem] = Field(default_factory=list)
    conversational_act: ConversationalAct = ConversationalAct.ACTIONABLE
    summary: str | None = None


class Task(BaseModel):
    """A single workflow task in the prioritized session task queue."""

    id: str
    type: TaskType
    task_class: TaskClass
    target_agent: str
    status: TaskStatus = TaskStatus.PENDING
    priority: int
    notes: str | None = None

    @field_validator("type")
    @classmethod
    def _validate_task_type(cls, value: str) -> str:
        cleaned = (value or "").strip()
        valid = get_registry().valid_task_types()
        if cleaned not in valid:
            allowed = ", ".join(sorted(valid))
            raise ValueError(
                f"Unknown task type '{value}'. Supported task types: {allowed}."
            )
        return cleaned


class TaskQueue(BaseModel):
    """Ordered list of workflow tasks."""

    tasks: list[Task] = Field(default_factory=list)


__all__ = [
    "ActionRequired",
    "AgentRole",
    "AuthStatus",
    "ConversationalAct",
    "GateType",
    "IntentAnalysis",
    "IntentId",
    "IntentItem",
    "LanguageCode",
    "Task",
    "TaskClass",
    "TaskQueue",
    "TaskStatus",
    "TaskType",
    "ToolStatus",
]
