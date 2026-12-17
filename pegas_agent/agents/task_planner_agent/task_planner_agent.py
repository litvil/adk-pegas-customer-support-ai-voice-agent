"""Single-turn task planner sub-agent organizing the prioritized task queue."""

from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.task_planner_agent.system_instructions import (
    build_task_planner_instruction,
)
from pegas_agent.agents.task_planner_agent.task_planner_agent_tools import (
    build_task_queue_tool,
)
from pegas_agent.config import get_generate_content_config, get_model
from pegas_agent.gates import AGENT_TASK_PLANNER
from pegas_agent.gates_callbacks import (
    make_before_agent_guard,
    make_before_tool_guard,
)


def build_task_planner_agent(model: str | None = None) -> Agent:
    """Construct a fresh single-turn task_planner_agent instance."""
    return Agent(
        name=AGENT_TASK_PLANNER,
        model=model if model is not None else get_model(),
        mode="single_turn",
        description=(
            "Single-turn task planner sub-agent that organizes extracted "
            "caller intents into a prioritized task queue (unrestricted "
            "intents first, then auto-injected MFA task if unverified, then "
            "restricted intents)."
        ),
        instruction=build_task_planner_instruction(),
        tools=[build_task_queue_tool],
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
        generate_content_config=get_generate_content_config(),
        before_agent_callback=make_before_agent_guard(AGENT_TASK_PLANNER),
        before_tool_callback=make_before_tool_guard(AGENT_TASK_PLANNER),
    )


task_planner_agent = build_task_planner_agent()
