"""Agents module for Pegas Bank customer support."""

from __future__ import annotations

from pegas_agent.agents.base import build_specialist_agent
from pegas_agent.agents.booking_agent import (
    booking_agent,
    build_booking_agent,
)
from pegas_agent.agents.intent_analyzer_agent import (
    build_intent_analyzer_agent,
    intent_analyzer_agent,
)
from pegas_agent.agents.knowledge_agent import (
    build_knowledge_agent,
    knowledge_agent,
)
from pegas_agent.agents.language_agent import (
    build_language_agent,
    language_agent,
)
from pegas_agent.agents.mfa_agent import build_mfa_agent, mfa_agent
from pegas_agent.agents.pegas_orchestrator import (
    ORCHESTRATOR_INSTRUCTION,
    build_pegas_agent,
    pegas_orchestrator,
)
from pegas_agent.agents.profile_agent import (
    build_profile_agent,
    profile_agent,
)
from pegas_agent.agents.task_planner_agent import (
    build_task_planner_agent,
    task_planner_agent,
)

__all__ = [
    "ORCHESTRATOR_INSTRUCTION",
    "booking_agent",
    "build_booking_agent",
    "build_intent_analyzer_agent",
    "build_knowledge_agent",
    "build_language_agent",
    "build_mfa_agent",
    "build_pegas_agent",
    "build_profile_agent",
    "build_specialist_agent",
    "build_task_planner_agent",
    "intent_analyzer_agent",
    "knowledge_agent",
    "language_agent",
    "mfa_agent",
    "pegas_orchestrator",
    "profile_agent",
    "task_planner_agent",
]
