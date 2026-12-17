"""General knowledge specialist sub-agent for Pegas Bank."""

from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.base import build_specialist_agent
from pegas_agent.agents.knowledge_agent.knowledge_agent_tools import (
    search_bank_knowledge_tool,
)
from pegas_agent.agents.knowledge_agent.system_instructions import (
    KNOWLEDGE_INSTRUCTION,
)
from pegas_agent.gates import AGENT_KNOWLEDGE


def build_knowledge_agent(model: str = "") -> Agent:
    """Construct a fresh knowledge_agent instance."""
    return build_specialist_agent(
        name=AGENT_KNOWLEDGE,
        model=model,
        description=(
            "Public Pegas Bank general knowledge specialist. Answers "
            "questions about bank products, rates, credit cards, mortgages, "
            "branches, and working hours under any auth_status once language "
            "is set."
        ),
        instruction=KNOWLEDGE_INSTRUCTION,
        tools=[search_bank_knowledge_tool],
    )


knowledge_agent = build_knowledge_agent()
