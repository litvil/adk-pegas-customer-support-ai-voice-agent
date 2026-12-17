"""Tools owned by language_agent."""

from __future__ import annotations

from typing import Any

from google.adk.tools.tool_context import ToolContext

from pegas_agent.enums import ActionRequired, LanguageCode, ToolStatus
from pegas_agent.gates import SUPPORTED_LANGUAGES, ensure_initial_state
from pegas_agent.planner import complete_active_task


def save_language_tool(
    language: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Save the caller's chosen conversation language ('en', 'fr-CA', 'ru')."""
    state = tool_context.state
    ensure_initial_state(state)

    cleaned = (language or "").strip()
    aliases = {
        "english": LanguageCode.EN.value,
        "en": LanguageCode.EN.value,
        "en-us": LanguageCode.EN.value,
        "en-ca": LanguageCode.EN.value,
        "french": LanguageCode.FR_CA.value,
        "french canadian": LanguageCode.FR_CA.value,
        "canadian french": LanguageCode.FR_CA.value,
        "francais": LanguageCode.FR_CA.value,
        "français": LanguageCode.FR_CA.value,
        "fr": LanguageCode.FR_CA.value,
        "fr-ca": LanguageCode.FR_CA.value,
        "russian": LanguageCode.RU.value,
        "ru": LanguageCode.RU.value,
        "русский": LanguageCode.RU.value,
    }
    normalized = aliases.get(cleaned.lower(), cleaned)
    if normalized not in SUPPORTED_LANGUAGES:
        return {
            "status": ToolStatus.ERROR,
            "message": (
                "Unsupported language. Choose 'en' (English), "
                "'fr-CA' (French Canadian), or 'ru' (Russian)."
            ),
        }

    state["language"] = normalized
    next_task = complete_active_task(
        state,
        task_type="language",
        summary=f"Selected language: {normalized}",
    )
    return {
        "status": ToolStatus.OK,
        "language": normalized,
        "current_task": next_task,
        "action_required": ActionRequired.TRANSFER_TO_ORCHESTRATOR,
    }


__all__ = ["save_language_tool"]
