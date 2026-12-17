"""Tools owned by profile_agent."""

from __future__ import annotations

import copy
from typing import Any

from google.adk.tools.tool_context import ToolContext

from pegas_agent.enums import ActionRequired, AuthStatus, ToolStatus
from pegas_agent.gates import (
    AGENT_PROFILE,
    block_message,
    ensure_initial_state,
    has_valid_language,
)
from pegas_agent.mocks.store import get_customer_profile


def get_customer_profile_tool(
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Retrieve the authenticated customer's Pegas Bank profile and accounts."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_PROFILE, state),
        }
    if state.get("auth_status") != AuthStatus.VERIFIED:
        return {
            "status": ToolStatus.ERROR,
            "message": block_message(AGENT_PROFILE, state),
        }

    profile = state.get("customer_profile")
    if not profile and state.get("customer_id"):
        profile = get_customer_profile(str(state["customer_id"]))
        if profile:
            state["customer_profile"] = profile

    if not profile:
        return {
            "status": ToolStatus.ERROR,
            "message": "Customer profile is not loaded in session state.",
        }

    return {
        "status": ToolStatus.OK,
        "profile": copy.deepcopy(profile),
    }


__all__ = ["get_customer_profile_tool"]
