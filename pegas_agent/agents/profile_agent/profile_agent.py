"""Customer profile information specialist sub-agent for Pegas Bank."""

from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.base import build_specialist_agent
from pegas_agent.agents.profile_agent.profile_agent_tools import (
    get_customer_profile_tool,
)
from pegas_agent.agents.profile_agent.system_instructions import (
    PROFILE_INSTRUCTION,
)
from pegas_agent.gates import AGENT_PROFILE


def build_profile_agent(model: str = "") -> Agent:
    """Construct a fresh profile_agent instance."""
    return build_specialist_agent(
        name=AGENT_PROFILE,
        model=model,
        description=(
            "Restricted profile and account specialist (requires "
            "auth_status == 'VERIFIED'). Provides the caller with information "
            "from their verified Pegas Bank customer profile and accounts."
        ),
        instruction=PROFILE_INSTRUCTION,
        tools=[get_customer_profile_tool],
    )


profile_agent = build_profile_agent()
