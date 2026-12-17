"""Conversational intent analyzer & intake sub-agent for Pegas Bank."""

from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.intent_analyzer_agent.system_instructions import (
    build_intent_analyzer_instruction,
)
from pegas_agent.agents.task_planner_agent import (
    build_task_planner_agent,
    build_task_queue_tool,
)
from pegas_agent.config import get_generate_content_config
from pegas_agent.gates import AGENT_INTENT_ANALYZER
from pegas_agent.gates_callbacks import (
    make_after_model_guard,
    make_before_agent_guard,
    make_before_tool_guard,
)


def build_intent_analyzer_agent(model: str = "") -> Agent:
    """Construct a fresh conversational intent_analyzer_agent instance."""
    planner_sub = build_task_planner_agent()
    return Agent(
        name=AGENT_INTENT_ANALYZER,
        model=model,
        mode="chat",
        description=(
            "Conversational intake and multi-intent analyzer agent. Greets "
            "the caller ('How can I help you?' or 'What else can I do for "
            "you?'), explains supported Pegas Bank operations, handles "
            "'let me think' / 'emm..' / 'can you repeat' smoothly until "
            "1..N concrete intents are determined, and plans the task queue."
        ),
        instruction=build_intent_analyzer_instruction(),
        sub_agents=[planner_sub],
        tools=[build_task_queue_tool],
        disallow_transfer_to_peers=True,
        generate_content_config=get_generate_content_config(thinking_level="LOW"),
        before_agent_callback=make_before_agent_guard(AGENT_INTENT_ANALYZER),
        before_tool_callback=make_before_tool_guard(AGENT_INTENT_ANALYZER),
        after_model_callback=make_after_model_guard(AGENT_INTENT_ANALYZER),
    )


intent_analyzer_agent = build_intent_analyzer_agent()
