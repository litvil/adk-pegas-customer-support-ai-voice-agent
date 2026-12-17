"""Runtime configuration for pegas_agent."""

from __future__ import annotations

import os
from contextlib import contextmanager
from contextvars import ContextVar

from google.genai import types as genai_types

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_LIVE_MODEL = "gemini-3.8-live"
DEFAULT_LIVE_VOICE = "Puck"
DEFAULT_THINKING_LEVEL = "LOW"
DEFAULT_LIVE_THINKING_LEVEL = "NONE"

_live_thinking: ContextVar[bool] = ContextVar(
    "pegas_live_thinking",
    default=False,
)

INPUT_SAMPLE_RATE = 16000
OUTPUT_SAMPLE_RATE = 24000

_VALID_THINKING_LEVELS: dict[str, genai_types.ThinkingLevel] = {
    "MINIMAL": genai_types.ThinkingLevel.MINIMAL,
    "LOW": genai_types.ThinkingLevel.LOW,
    "MEDIUM": genai_types.ThinkingLevel.MEDIUM,
    "HIGH": genai_types.ThinkingLevel.HIGH,
}


def get_model() -> str:
    """Return the model name configured for unary/text ADK agents."""
    return os.environ.get("ADK_MODEL", DEFAULT_MODEL)


def get_live_model() -> str:
    """Return the model name configured for Gemini Live streaming."""
    return os.environ.get("LIVE_MODEL", DEFAULT_LIVE_MODEL)


def get_live_voice() -> str:
    """Return the prebuilt voice name for Gemini Live speech output."""
    return os.environ.get("LIVE_VOICE", DEFAULT_LIVE_VOICE)


def get_thinking_level() -> str:
    """Return the text-model thinking level (MINIMAL, LOW, MEDIUM, HIGH)."""
    return (
        os.environ.get("ADK_THINKING_LEVEL", DEFAULT_THINKING_LEVEL)
        .strip()
        .upper()
    )


def get_live_thinking_level() -> str:
    """Return the thinking level used by agents built on LIVE_MODEL.

    Gemini Live rejects thinking_level, so the default is NONE.
    """
    return (
        os.environ.get(
            "LIVE_THINKING_LEVEL",
            DEFAULT_LIVE_THINKING_LEVEL,
        )
        .strip()
        .upper()
    )


@contextmanager
def live_thinking_scope():
    """Make generate-content config read LIVE_THINKING_LEVEL."""
    token = _live_thinking.set(True)
    try:
        yield
    finally:
        _live_thinking.reset(token)


def get_generate_content_config(
    thinking_level: str | None = None,
) -> genai_types.GenerateContentConfig | None:
    """Build a GenerateContentConfig with the configured ThinkingConfig.

    Inside ``live_thinking_scope``, ``LIVE_THINKING_LEVEL`` wins over an
    explicit ``thinking_level`` so a specialist cannot send a level the
    live model rejects.
    """
    if _live_thinking.get():
        raw = get_live_thinking_level()
    else:
        raw = (
            thinking_level
            if thinking_level is not None
            else get_thinking_level()
        )
    cleaned = raw.strip().upper()
    if cleaned in ("", "NONE", "OFF", "DEFAULT", "UNSPECIFIED"):
        return None
    if cleaned in ("0", "DISABLED"):
        return genai_types.GenerateContentConfig(
            thinking_config=genai_types.ThinkingConfig(thinking_budget=0),
        )
    level_enum = _VALID_THINKING_LEVELS.get(cleaned)
    if level_enum is None:
        return None
    return genai_types.GenerateContentConfig(
        thinking_config=genai_types.ThinkingConfig(
            thinking_level=level_enum,
        ),
    )
