"""Mandatory first-phase language collection sub-agent for Pegas Bank."""

from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.language_agent.language_agent_tools import (
    save_language_tool,
)
from pegas_agent.agents.language_agent.system_instructions import (
    LANGUAGE_INSTRUCTION,
)
from pegas_agent.config import get_generate_content_config
from pegas_agent.gates import AGENT_LANGUAGE
from pegas_agent.gates_callbacks import (
    make_after_model_guard,
    make_before_agent_guard,
    make_before_tool_guard,
)


def build_language_agent(model: str = "") -> Agent:
    """Construct a fresh language_agent instance."""
    return Agent(
        name=AGENT_LANGUAGE,
        model=model,
        mode="chat",
        description=(
            "Mandatory first-step specialist that collects the caller's "
            "preferred conversation language: English (en), Canadian French "
            "(fr-CA), or Russian (ru)."
        ),
        instruction=LANGUAGE_INSTRUCTION,
        tools=[save_language_tool],
        disallow_transfer_to_peers=True,
        generate_content_config=get_generate_content_config(),
        before_agent_callback=make_before_agent_guard(AGENT_LANGUAGE),
        before_tool_callback=make_before_tool_guard(AGENT_LANGUAGE),
        after_model_callback=make_after_model_guard(AGENT_LANGUAGE),
    )


language_agent = build_language_agent()
