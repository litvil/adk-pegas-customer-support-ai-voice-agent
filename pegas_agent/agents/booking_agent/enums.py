"""Booking-specific state machine phase enums for booking_agent."""

from __future__ import annotations

from enum import StrEnum


class BookingPhase(StrEnum):
    """Branch appointment booking phases in session.state['booking_phase']."""

    IDLE = "IDLE"
    COLLECTING = "COLLECTING"
    READY_TO_BOOK = "READY_TO_BOOK"
    CONFIRMED = "CONFIRMED"


__all__ = ["BookingPhase"]
