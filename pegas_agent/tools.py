"""Shared cross-agent task lifecycle tool for Pegas Bank support workflows."""

from __future__ import annotations

import copy
from typing import Any

from google.adk.tools.tool_context import ToolContext

from pegas_agent.enums import ActionRequired, ToolStatus
from pegas_agent.gates import (
    AGENT_KNOWLEDGE,
    block_message,
    ensure_initial_state,
    has_valid_language,
)
from pegas_agent.planner import complete_active_task


def complete_current_task_tool(
    tool_context: ToolContext,
    summary: str | None = None,
) -> dict[str, Any]:
    """Mark the currently active task in task_queue as COMPLETED and advance."""
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_KNOWLEDGE, state),
        }

    next_task = complete_active_task(state, summary=summary)
    if summary and summary.strip():
        state["_pending_task_summary"] = summary.strip()
    next_agent = (
        next_task.get("target_agent") if isinstance(next_task, dict) else None
    )
    return {
        "status": ToolStatus.COMPLETED,
        "completed_summary": summary,
        "next_task": next_task,
        "next_agent": next_agent,
        "task_queue": copy.deepcopy(state.get("task_queue", [])),
        "action_required": ActionRequired.TRANSFER_TO_ORCHESTRATOR,
        "response_requirement": (
            "If you have not yet said completed_summary in this turn, say "
            "it once, then call transfer_to_agent. Do not say it again. "
            "The next agent must not repeat completed_summary."
        ),
    }


__all__ = ["complete_current_task_tool"]
