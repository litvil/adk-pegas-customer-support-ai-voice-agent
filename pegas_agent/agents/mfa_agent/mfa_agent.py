"""Stateful 2-step MFA sub-agent (Option A) for Pegas Bank."""

from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.mfa_agent.mfa_agent_tools import (
    lookup_customer_profile_tool,
    send_otp_tool,
    update_pii_tool,
    verify_otp_tool,
)
from pegas_agent.agents.mfa_agent.system_instructions import MFA_INSTRUCTION
from pegas_agent.config import get_generate_content_config
from pegas_agent.gates import AGENT_MFA
from pegas_agent.gates_callbacks import (
    make_after_model_guard,
    make_before_agent_guard,
    make_before_tool_guard,
)


def build_mfa_agent(model: str = "") -> Agent:
    """Construct a fresh stateful mfa_agent instance (Option A)."""
    return Agent(
        name=AGENT_MFA,
        model=model,
        mode="chat",
        description=(
            "Two-step Multi-Factor Authentication (MFA) specialist. Step 1: "
            "collects date of birth, phone number, and postal code to locate "
            "the customer profile. Step 2: asks the caller to choose SMS or "
            "email channel, dispatches a mock OTP, and validates the 6-digit "
            "code."
        ),
        instruction=MFA_INSTRUCTION,
        tools=[
            update_pii_tool,
            lookup_customer_profile_tool,
            send_otp_tool,
            verify_otp_tool,
        ],
        disallow_transfer_to_peers=True,
        generate_content_config=get_generate_content_config(),
        before_agent_callback=make_before_agent_guard(AGENT_MFA),
        before_tool_callback=make_before_tool_guard(AGENT_MFA),
        after_model_callback=make_after_model_guard(AGENT_MFA),
    )


mfa_agent = build_mfa_agent()
