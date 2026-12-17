"""MFA-specific state and channel enums for mfa_agent."""

from __future__ import annotations

from enum import StrEnum


class MfaPhase(StrEnum):
    """2-step MFA state machine phases in session.state['mfa_phase']."""

    IDENTIFICATION = "IDENTIFICATION"
    CHANNEL_SELECTION = "CHANNEL_SELECTION"
    OTP_SENT = "OTP_SENT"
    COMPLETED = "COMPLETED"
    LOCKED = "LOCKED"


class OtpChannel(StrEnum):
    """Supported OTP delivery channels."""

    SMS = "sms"
    EMAIL = "email"


__all__ = ["MfaPhase", "OtpChannel"]
