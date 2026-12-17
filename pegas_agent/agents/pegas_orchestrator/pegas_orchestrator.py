"""Root stateful orchestrator agent for Pegas Bank customer support."""

from __future__ import annotations

from google.adk.agents import Agent, LlmAgent

from pegas_agent.agents.pegas_orchestrator.system_instructions import (
    ORCHESTRATOR_INSTRUCTION,
    build_orchestrator_instruction,
)
from pegas_agent.agents.task_planner_agent.task_planner_agent_tools import (
    build_task_queue_tool,
)
from pegas_agent.config import (
    get_generate_content_config,
    get_live_model,
    get_model,
    live_thinking_scope,
)
from pegas_agent.gates import AGENT_ORCHESTRATOR
from pegas_agent.gates_callbacks import (
    make_after_model_guard,
    make_before_agent_guard,
    make_before_tool_guard,
)
from pegas_agent.registry import get_registry
from pegas_agent.tools import complete_current_task_tool

# Configure ADK default models so ADK Web UI text mode (run_async) uses
# ADK_MODEL while Live voice mode (run_live) uses LIVE_MODEL (gemini-3.8-live).
LlmAgent.set_default_model(get_model())
LlmAgent.set_default_live_model(get_live_model())


def build_pegas_agent(model: str = "") -> Agent:
    """Construct a complete Pegas Bank orchestrator and sub-agent hierarchy.

    A tree bound to ``LIVE_MODEL`` reads ``LIVE_THINKING_LEVEL``. Text trees
    keep ``ADK_THINKING_LEVEL``.
    """
    if model and model == get_live_model():
        with live_thinking_scope():
            return _build_pegas_agent(model)
    return _build_pegas_agent(model)


def _build_pegas_agent(model: str) -> Agent:
    """Construct the orchestrator after the thinking scope is selected."""
    sub_agents = get_registry().build_orchestrator_sub_agents(model=model)

    return Agent(
        name=AGENT_ORCHESTRATOR,
        model=model,
        mode="chat",
        description=(
            "Pegas Bank live voice customer support orchestrator that routes "
            "callers across mandatory language selection, conversational "
            "multi-intent intake & task queue planning, public general "
            "knowledge, 2-step MFA, profile inquiries, and branch appointment "
            "booking."
        ),
        instruction=build_orchestrator_instruction(),
        tools=[build_task_queue_tool, complete_current_task_tool],
        sub_agents=sub_agents,
        generate_content_config=get_generate_content_config(),
        before_agent_callback=make_before_agent_guard(AGENT_ORCHESTRATOR),
        before_tool_callback=make_before_tool_guard(AGENT_ORCHESTRATOR),
        after_model_callback=make_after_model_guard(AGENT_ORCHESTRATOR),
    )


pegas_orchestrator = build_pegas_agent()

__all__ = [
    "ORCHESTRATOR_INSTRUCTION",
    "build_pegas_agent",
    "pegas_orchestrator",
]
