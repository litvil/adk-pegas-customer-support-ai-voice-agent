"""Branch appointment booking specialist sub-agent for Pegas Bank."""

from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.base import build_specialist_agent
from pegas_agent.agents.booking_agent.booking_agent_tools import (
    book_branch_appointment_tool,
    list_bank_branches_tool,
    update_booking_details_tool,
)
from pegas_agent.agents.booking_agent.system_instructions import (
    BOOKING_INSTRUCTION,
)
from pegas_agent.gates import AGENT_BOOKING


def build_booking_agent(model: str = "") -> Agent:
    """Construct a fresh booking_agent instance."""
    return build_specialist_agent(
        name=AGENT_BOOKING,
        model=model,
        description=(
            "Restricted branch appointment booking specialist (requires "
            "auth_status == 'VERIFIED'). Books an in-person appointment at a "
            "Pegas Bank branch (#101, #202, #303) using full_name from the "
            "customer profile plus branch_number, date, and time."
        ),
        instruction=BOOKING_INSTRUCTION,
        tools=[
            list_bank_branches_tool,
            update_booking_details_tool,
            book_branch_appointment_tool,
        ],
        include_complete_task_tool=False,
    )


booking_agent = build_booking_agent()
