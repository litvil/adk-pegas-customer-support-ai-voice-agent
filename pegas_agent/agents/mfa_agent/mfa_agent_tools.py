"""Tools owned by mfa_agent."""

from __future__ import annotations

import copy
import re
from typing import Any

from google.adk.tools.tool_context import ToolContext

from pegas_agent.agents.mfa_agent.enums import MfaPhase, OtpChannel
from pegas_agent.enums import ActionRequired, AuthStatus, ToolStatus
from pegas_agent.gates import (
    AGENT_MFA,
    block_message,
    ensure_initial_state,
    has_valid_language,
)
from pegas_agent.mocks.store import (
    dispatch_mock_otp,
    find_customer_by_pii,
    mask_email,
    mask_phone,
    normalize_dob,
    normalize_phone,
    normalize_postal_code,
    verify_otp_code,
)
from pegas_agent.planner import complete_active_task, fail_active_task

MAX_OTP_ATTEMPTS = 3


def update_pii_tool(
    tool_context: ToolContext,
    dob: str | None = None,
    phone: str | None = None,
    postal_code: str | None = None,
) -> dict[str, Any]:
    """Collect or update caller PII (dob, phone, postal_code) for MFA Step 1.

    If the caller corrects PII while in CHANNEL_SELECTION or OTP_SENT, rewinds
    mfa_phase back to IDENTIFICATION so the profile can be re-verified.
    """
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_MFA, state),
        }
    if state.get("auth_status") == AuthStatus.LOCKED_OUT:
        return {
            "status": ToolStatus.ERROR,
            "message": block_message(AGENT_MFA, state),
        }

    collected = dict(
        state.get("collected_pii")
        or {"dob": None, "phone": None, "postal_code": None}
    )

    changed = False
    if dob is not None and dob.strip():
        norm_dob = normalize_dob(dob)
        if collected.get("dob") != norm_dob:
            collected["dob"] = norm_dob
            changed = True
    if phone is not None and phone.strip():
        norm_phone = normalize_phone(phone)
        if collected.get("phone") != norm_phone:
            collected["phone"] = norm_phone
            changed = True
    if postal_code is not None and postal_code.strip():
        norm_postal = normalize_postal_code(postal_code)
        if collected.get("postal_code") != norm_postal:
            collected["postal_code"] = norm_postal
            changed = True

    state["collected_pii"] = collected

    current_phase = state.get("mfa_phase", MfaPhase.IDENTIFICATION)
    rewound = False
    if changed and current_phase in (
        MfaPhase.CHANNEL_SELECTION,
        MfaPhase.OTP_SENT,
    ):
        state["mfa_phase"] = MfaPhase.IDENTIFICATION.value
        state["auth_status"] = AuthStatus.IN_PROGRESS.value
        state["customer_id"] = None
        state["customer_profile"] = None
        state["otp_channel"] = None
        state["otp_destination"] = None
        rewound = True

    missing_fields = [
        key for key in ("dob", "phone", "postal_code") if not collected.get(key)
    ]
    return {
        "status": ToolStatus.OK,
        "mfa_phase": state.get("mfa_phase", MfaPhase.IDENTIFICATION.value),
        "collected_pii": copy.deepcopy(collected),
        "missing_fields": missing_fields,
        "ready_for_lookup": len(missing_fields) == 0,
        "rewound_to_identification": rewound,
    }


def lookup_customer_profile_tool(
    tool_context: ToolContext,
) -> dict[str, Any]:
    """MFA Step 1: Look up customer profile by collected DOB, phone, postal."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_MFA, state),
        }
    if state.get("auth_status") == AuthStatus.LOCKED_OUT:
        return {
            "status": ToolStatus.ERROR,
            "message": block_message(AGENT_MFA, state),
        }

    collected = state.get("collected_pii") or {}
    dob = collected.get("dob")
    phone = collected.get("phone")
    postal_code = collected.get("postal_code")
    missing = [
        k for k in ("dob", "phone", "postal_code") if not collected.get(k)
    ]
    if missing:
        return {
            "status": ToolStatus.INCOMPLETE_PII,
            "missing_fields": missing,
            "message": (
                "Missing required identification fields: "
                f"{', '.join(missing)}."
            ),
        }

    match = find_customer_by_pii(
        dob=str(dob),
        phone=str(phone),
        postal_code=str(postal_code),
    )
    if not match:
        state["mfa_phase"] = MfaPhase.IDENTIFICATION.value
        return {
            "status": ToolStatus.NOT_FOUND,
            "mfa_phase": MfaPhase.IDENTIFICATION,
            "message": (
                "No Pegas Bank customer profile matched the provided date of "
                "birth, phone number, and postal code. Please check and retry."
            ),
        }

    profile = match["profile"]
    state["customer_id"] = match["customer_id"]
    state["customer_profile"] = profile
    state["auth_status"] = AuthStatus.IN_PROGRESS.value
    state["mfa_phase"] = MfaPhase.CHANNEL_SELECTION.value

    return {
        "status": ToolStatus.FOUND,
        "mfa_phase": MfaPhase.CHANNEL_SELECTION,
        "customer_id": match["customer_id"],
        "full_name": profile["full_name"],
        "available_channels": {
            OtpChannel.SMS.value: mask_phone(profile["phone"]),
            OtpChannel.EMAIL.value: mask_email(profile["email"]),
        },
        "next_step": "Ask caller to choose 'sms' or 'email' for OTP delivery.",
    }


def send_otp_tool(
    channel: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """MFA Step 2a: Dispatch mock 6-digit OTP to caller's 'sms' or 'email'."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_MFA, state),
        }
    if state.get("auth_status") == AuthStatus.LOCKED_OUT:
        return {
            "status": ToolStatus.ERROR,
            "message": block_message(AGENT_MFA, state),
        }

    customer_id = state.get("customer_id")
    mfa_phase = state.get("mfa_phase")
    if not customer_id or mfa_phase not in (
        MfaPhase.CHANNEL_SELECTION,
        MfaPhase.OTP_SENT,
    ):
        return {
            "status": ToolStatus.ERROR,
            "message": (
                "Customer profile must be located in Step 1 before sending "
                "an OTP code."
            ),
        }

    norm_channel = (channel or "").strip().lower()
    if norm_channel in ("text", "text message", "phone", OtpChannel.SMS):
        norm_channel = OtpChannel.SMS.value
    elif norm_channel in (OtpChannel.EMAIL, "e-mail", "mail"):
        norm_channel = OtpChannel.EMAIL.value

    if norm_channel not in (OtpChannel.SMS, OtpChannel.EMAIL):
        return {
            "status": ToolStatus.ERROR,
            "message": "Invalid channel. Choose 'sms' or 'email'.",
        }

    dispatch = dispatch_mock_otp(customer_id=customer_id, channel=norm_channel)
    state["otp_channel"] = norm_channel
    state["otp_destination"] = dispatch["destination"]
    state["mfa_phase"] = MfaPhase.OTP_SENT.value
    state["otp_attempts"] = 0

    return {
        "status": ToolStatus.OTP_SENT,
        "mfa_phase": MfaPhase.OTP_SENT,
        "channel": norm_channel,
        "destination": dispatch["destination"],
        "message": (
            f"A 6-digit verification code was sent via {norm_channel} to "
            f"{dispatch['destination']}."
        ),
    }


def verify_otp_tool(
    code: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """MFA Step 2b: Validate the 6-digit OTP code spoken or typed by caller."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_MFA, state),
        }
    if state.get("auth_status") == AuthStatus.LOCKED_OUT:
        return {
            "status": ToolStatus.LOCKED_OUT,
            "message": block_message(AGENT_MFA, state),
            "action_required": ActionRequired.TRANSFER_TO_ORCHESTRATOR,
        }
    if state.get("mfa_phase") != MfaPhase.OTP_SENT:
        return {
            "status": ToolStatus.ERROR,
            "message": (
                "An OTP code has not been dispatched yet. Call send_otp_tool "
                "first."
            ),
        }

    digits = re.sub(r"\D", "", code or "")
    # VAD pause safeguard: if fewer than 6 digits were captured, do not burn
    # an attempt.
    if len(digits) < 6:
        return {
            "status": ToolStatus.INCOMPLETE_CODE,
            "digits_received": len(digits),
            "message": (
                "Please provide all 6 digits of your verification code."
            ),
        }

    if verify_otp_code(digits):
        state["auth_status"] = AuthStatus.VERIFIED.value
        state["mfa_phase"] = MfaPhase.COMPLETED.value
        next_task = complete_active_task(
            state,
            task_type="mfa",
            summary="MFA completed and identity verified.",
        )
        return {
            "status": ToolStatus.VERIFIED,
            "auth_status": AuthStatus.VERIFIED,
            "mfa_phase": MfaPhase.COMPLETED,
            "next_task": next_task,
            "action_required": ActionRequired.TRANSFER_TO_ORCHESTRATOR,
        }

    attempts = int(state.get("otp_attempts", 0)) + 1
    state["otp_attempts"] = attempts
    remaining = max(0, MAX_OTP_ATTEMPTS - attempts)

    if attempts >= MAX_OTP_ATTEMPTS:
        state["auth_status"] = AuthStatus.LOCKED_OUT.value
        state["mfa_phase"] = MfaPhase.LOCKED.value
        fail_active_task(
            state,
            task_type="mfa",
            reason="Locked out after 3 failed OTP attempts.",
        )
        return {
            "status": ToolStatus.LOCKED_OUT,
            "auth_status": AuthStatus.LOCKED_OUT,
            "mfa_phase": MfaPhase.LOCKED,
            "attempts_remaining": 0,
            "message": block_message(AGENT_MFA, state),
            "action_required": ActionRequired.TRANSFER_TO_ORCHESTRATOR,
        }

    return {
        "status": ToolStatus.INVALID_CODE,
        "mfa_phase": MfaPhase.OTP_SENT,
        "attempts_remaining": remaining,
        "message": (
            f"Incorrect verification code. You have {remaining} "
            "attempt(s) remaining."
        ),
    }


__all__ = [
    "MAX_OTP_ATTEMPTS",
    "lookup_customer_profile_tool",
    "send_otp_tool",
    "update_pii_tool",
    "verify_otp_tool",
]
