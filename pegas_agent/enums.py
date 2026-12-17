"""Strongly-typed StrEnum definitions for shared Pegas Bank state and tools."""

from __future__ import annotations

from enum import StrEnum


class LanguageCode(StrEnum):
    """Supported conversation languages."""

    EN = "en"
    FR_CA = "fr-CA"
    RU = "ru"


class AuthStatus(StrEnum):
    """Caller identity verification states in session.state['auth_status']."""

    UNVERIFIED = "UNVERIFIED"
    IN_PROGRESS = "IN_PROGRESS"
    VERIFIED = "VERIFIED"
    LOCKED_OUT = "LOCKED_OUT"


class ActionRequired(StrEnum):
    """Next orchestrator/agent routing actions returned by tools and guards."""

    TRANSFER_TO_LANGUAGE_AGENT = "TRANSFER_TO_LANGUAGE_AGENT"
    TRANSFER_TO_ORCHESTRATOR = "TRANSFER_TO_ORCHESTRATOR"


class TaskClass(StrEnum):
    """Authorization classification for a workflow task or intent."""

    UNRESTRICTED = "unrestricted"
    GATE = "gate"
    RESTRICTED = "restricted"


class TaskStatus(StrEnum):
    """Lifecycle status of a task in session.state['task_queue']."""

    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ConversationalAct(StrEnum):
    """Conversational act classification of a caller utterance."""

    ACTIONABLE = "actionable"
    HESITATION = "hesitation"
    REPEAT_REQUEST = "repeat_request"
    CLARIFICATION_NEEDED = "clarification_needed"
    GREETING_OR_CHITCHAT = "greeting_or_chitchat"


class AgentRole(StrEnum):
    """Architectural role of a registered sub-agent."""

    GATE = "gate"
    INTAKE = "intake"
    PLANNER = "planner"
    SPECIALIST = "specialist"


class GateType(StrEnum):
    """System gate types enforced by before_agent/before_tool callbacks."""

    LANGUAGE = "language"
    MFA = "mfa"


class ToolStatus(StrEnum):
    """Standardized status codes returned in tool response dicts."""

    OK = "ok"
    ERROR = "error"
    AWAITING_INTENT = "awaiting_intent"
    COMPLETED = "completed"
    INCOMPLETE_PII = "incomplete_pii"
    NOT_FOUND = "not_found"
    FOUND = "found"
    OTP_SENT = "otp_sent"
    INCOMPLETE_CODE = "incomplete_code"
    VERIFIED = "verified"
    LOCKED_OUT = "locked_out"
    INVALID_CODE = "invalid_code"
    INCOMPLETE_BOOKING = "incomplete_booking"
    CONFIRMED = "confirmed"


__all__ = [
    "ActionRequired",
    "AgentRole",
    "AuthStatus",
    "ConversationalAct",
    "GateType",
    "LanguageCode",
    "TaskClass",
    "TaskStatus",
    "ToolStatus",
]
