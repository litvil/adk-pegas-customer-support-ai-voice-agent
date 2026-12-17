"""Tools owned by booking_agent."""

from __future__ import annotations

import copy
from typing import Any

from google.adk.tools.tool_context import ToolContext

from pegas_agent.agents.booking_agent.enums import BookingPhase
from pegas_agent.enums import ActionRequired, AuthStatus, ToolStatus
from pegas_agent.gates import (
    AGENT_BOOKING,
    block_message,
    ensure_initial_state,
    has_valid_language,
)
from pegas_agent.mocks.store import (
    create_appointment,
    get_branch_info,
    get_customer_profile,
    list_branches,
    normalize_branch_number,
)
from pegas_agent.planner import complete_active_task


def list_bank_branches_tool(
    tool_context: ToolContext,
) -> dict[str, Any]:
    """List available Pegas Bank branches for appointment booking."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_BOOKING, state),
        }

    profile = state.get("customer_profile") or {}
    return {
        "status": ToolStatus.OK,
        "home_branch_number": profile.get("home_branch_number"),
        "branches": list_branches(),
    }


def update_booking_details_tool(
    tool_context: ToolContext,
    branch_number: str | None = None,
    date: str | None = None,
    time: str | None = None,
) -> dict[str, Any]:
    """Collect or update branch_number, date, and time for a branch visit."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_BOOKING, state),
        }
    if state.get("auth_status") != AuthStatus.VERIFIED:
        return {
            "status": ToolStatus.ERROR,
            "message": block_message(AGENT_BOOKING, state),
        }

    draft = dict(
        state.get("booking_draft")
        or {"branch_number": None, "date": None, "time": None}
    )

    if branch_number is not None and branch_number.strip():
        norm_branch = normalize_branch_number(branch_number)
        branch_info = get_branch_info(norm_branch)
        if not branch_info:
            return {
                "status": ToolStatus.ERROR,
                "message": (
                    f"Unknown branch '{branch_number}'. Available Pegas Bank "
                    "branches are 101 (Downtown Toronto), 202 (Montreal Peel), "
                    "and 303 (North York Centre)."
                ),
            }
        draft["branch_number"] = norm_branch

    if date is not None and date.strip():
        draft["date"] = date.strip()
    if time is not None and time.strip():
        draft["time"] = time.strip()

    state["booking_draft"] = draft

    missing = [
        k for k in ("branch_number", "date", "time") if not draft.get(k)
    ]
    ready = len(missing) == 0
    state["booking_phase"] = (
        BookingPhase.READY_TO_BOOK.value
        if ready
        else BookingPhase.COLLECTING.value
    )

    profile = state.get("customer_profile") or {}
    branch_meta = (
        get_branch_info(draft["branch_number"])
        if draft.get("branch_number")
        else None
    )

    return {
        "status": ToolStatus.OK,
        "booking_phase": state["booking_phase"],
        "full_name": profile.get("full_name"),
        "booking_draft": copy.deepcopy(draft),
        "branch": branch_meta,
        "missing_fields": missing,
        "ready_to_book": ready,
    }


def book_branch_appointment_tool(
    tool_context: ToolContext,
    branch_number: str | None = None,
    date: str | None = None,
    time: str | None = None,
) -> dict[str, Any]:
    """Confirm and book the branch visit appointment using profile full_name."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_BOOKING, state),
        }
    if state.get("auth_status") != AuthStatus.VERIFIED:
        return {
            "status": ToolStatus.ERROR,
            "message": block_message(AGENT_BOOKING, state),
        }

    if branch_number or date or time:
        update_res = update_booking_details_tool(
            tool_context=tool_context,
            branch_number=branch_number,
            date=date,
            time=time,
        )
        if update_res.get("status") == ToolStatus.ERROR:
            return update_res

    draft = state.get("booking_draft") or {}
    missing = [
        k for k in ("branch_number", "date", "time") if not draft.get(k)
    ]
    if missing:
        return {
            "status": ToolStatus.INCOMPLETE_BOOKING,
            "missing_fields": missing,
            "message": (
                "Missing required appointment fields: "
                f"{', '.join(missing)}."
            ),
        }

    profile = state.get("customer_profile")
    customer_id = state.get("customer_id")
    if not profile and customer_id:
        profile = get_customer_profile(str(customer_id))
        if profile:
            state["customer_profile"] = profile

    full_name = (profile or {}).get("full_name")
    if not customer_id or not full_name:
        return {
            "status": ToolStatus.ERROR,
            "message": "Customer profile with full_name is not available.",
        }

    appointment = create_appointment(
        customer_id=str(customer_id),
        full_name=str(full_name),
        branch_number=str(draft["branch_number"]),
        date=str(draft["date"]),
        time=str(draft["time"]),
    )
    state["last_appointment"] = appointment
    state["booking_phase"] = BookingPhase.CONFIRMED.value

    next_task = complete_active_task(
        state,
        task_type="book_appointment",
        summary=(
            f"Booked appointment {appointment['appointment_id']} at branch "
            f"{appointment['branch_number']} on {appointment['date']} at "
            f"{appointment['time']}."
        ),
    )

    return {
        "status": ToolStatus.CONFIRMED,
        "booking_phase": BookingPhase.CONFIRMED,
        "appointment": appointment,
        "next_task": next_task,
        "action_required": ActionRequired.TRANSFER_TO_ORCHESTRATOR,
    }


__all__ = [
    "book_branch_appointment_tool",
    "list_bank_branches_tool",
    "update_booking_details_tool",
]
