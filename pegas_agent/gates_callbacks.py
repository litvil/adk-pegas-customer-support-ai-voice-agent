"""ADK before_agent, before_tool, and after_model callbacks for Pegas."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from google.genai import types as genai_types

from pegas_agent.enums import ActionRequired, ToolStatus
from pegas_agent.gates import (
    AGENT_LANGUAGE,
    AGENT_ORCHESTRATOR,
    all_sub_agents,
    block_message,
    ensure_initial_state,
    has_valid_language,
    is_agent_allowed,
)

# Allow ASCII, Latin-1/Latin-Extended (en, fr-CA), Cyrillic (ru), and standard
# punctuation/currency symbols; strip stray out-of-script BPE glitch tokens
# (such as Malayalam ' നാ' at tool-call boundaries).
_OUT_OF_SCRIPT_RE = re.compile(r"[^\u0009-\u024F\u0400-\u04FF\u2000-\u21FF]+")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def sanitize_model_text(text: str) -> str:
    """Strip stray out-of-script tokens while preserving en, fr-CA, and ru."""
    cleaned = _OUT_OF_SCRIPT_RE.sub("", text)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned)
    return cleaned.strip()


def guard_agent_access(
    agent_name: str,
    callback_context: Any,
) -> genai_types.Content | None:
    """Block sub-agent execution when language or auth guardrails fail."""
    state = callback_context.state
    ensure_initial_state(state)
    if is_agent_allowed(agent_name, state):
        return None
    return genai_types.Content(
        role="model",
        parts=[genai_types.Part(text=block_message(agent_name, state))],
    )


def make_before_agent_guard(
    agent_name: str,
) -> Callable[[Any], genai_types.Content | None]:
    """Build a before_agent_callback bound to agent_name."""

    def _guard(callback_context: Any) -> genai_types.Content | None:
        return guard_agent_access(agent_name, callback_context)

    return _guard


def guard_tool_access(
    owner_agent_name: str,
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
) -> dict[str, Any] | None:
    """Intercept unauthorized transfer_to_agent and tool calls safely."""
    state = tool_context.state
    ensure_initial_state(state)
    tool_name = getattr(tool, "name", "") or ""

    # Mandatory language phase: nothing except language_agent transfer and
    # save_language_tool may execute before language is set in state.
    if not has_valid_language(state):
        if tool_name == "save_language_tool":
            return None
        if tool_name == "transfer_to_agent":
            target = str((args or {}).get("agent_name", ""))
            if target in (AGENT_LANGUAGE, AGENT_ORCHESTRATOR):
                return None
            return {
                "status": ToolStatus.ERROR,
                "blocked_agent": target,
                "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
                "message": block_message(target or AGENT_LANGUAGE, state),
            }
        return {
            "status": ToolStatus.ERROR,
            "blocked_agent": tool_name or owner_agent_name,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(owner_agent_name, state),
        }

    if tool_name == "transfer_to_agent":
        target = str((args or {}).get("agent_name", ""))
        if target and not is_agent_allowed(target, state):
            return {
                "status": ToolStatus.ERROR,
                "blocked_agent": target,
                "message": block_message(target, state),
            }
        return None

    if tool_name in all_sub_agents() and not is_agent_allowed(tool_name, state):
        return {
            "status": ToolStatus.ERROR,
            "blocked_agent": tool_name,
            "message": block_message(tool_name, state),
        }

    if owner_agent_name != AGENT_ORCHESTRATOR and not is_agent_allowed(
        owner_agent_name, state
    ):
        return {
            "status": ToolStatus.ERROR,
            "blocked_agent": owner_agent_name,
            "message": block_message(owner_agent_name, state),
        }

    return None


def make_before_tool_guard(
    owner_agent_name: str,
) -> Callable[[Any, dict[str, Any], Any], dict[str, Any] | None]:
    """Build a before_tool_callback bound to owner_agent_name."""

    def _guard(
        tool: Any,
        args: dict[str, Any],
        tool_context: Any,
    ) -> dict[str, Any] | None:
        return guard_tool_access(owner_agent_name, tool, args, tool_context)

    return _guard


def guard_after_model(
    agent_name: str,
    callback_context: Any,
    llm_response: Any,
) -> Any:
    """Sanitize model text parts and ensure completed task answers are shown."""
    del agent_name
    content = getattr(llm_response, "content", None)
    parts = getattr(content, "parts", None) if content is not None else None
    if not parts:
        return None

    state = getattr(callback_context, "state", None)
    has_visible_text = False
    has_spoken_audio = False
    has_transfer_call = False

    for part in parts:
        if getattr(part, "thought", False):
            continue
        raw_text = getattr(part, "text", None)
        if isinstance(raw_text, str) and raw_text:
            cleaned = sanitize_model_text(raw_text)
            part.text = cleaned
            if cleaned:
                has_visible_text = True
        inline = getattr(part, "inline_data", None)
        mime = getattr(inline, "mime_type", None) or ""
        if getattr(inline, "data", None) and mime.startswith("audio/"):
            has_spoken_audio = True
        fn_call = getattr(part, "function_call", None)
        if fn_call is not None and getattr(fn_call, "name", "") == (
            "transfer_to_agent"
        ):
            has_transfer_call = True

    output_tx = getattr(llm_response, "output_transcription", None)
    if getattr(output_tx, "text", None):
        has_spoken_audio = True

    already_spoken = has_visible_text or has_spoken_audio

    if state is not None:
        pending_summary = state.get("_pending_task_summary")
        if already_spoken and pending_summary:
            state["_pending_task_summary"] = None
        elif (
            not already_spoken
            and has_transfer_call
            and isinstance(pending_summary, str)
            and pending_summary.strip()
        ):
            parts.insert(
                0,
                genai_types.Part(text=sanitize_model_text(pending_summary)),
            )
            state["_pending_task_summary"] = None

    return None


def make_after_model_guard(
    agent_name: str,
) -> Callable[..., Any]:
    """Build an after_model_callback bound to agent_name."""

    def _guard(
        callback_context: Any,
        llm_response: Any,
    ) -> Any:
        return guard_after_model(agent_name, callback_context, llm_response)

    return _guard
