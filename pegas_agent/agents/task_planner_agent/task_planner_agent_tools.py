"""Tools owned by task_planner_agent (and shared with intake/orchestrator)."""

from __future__ import annotations

from typing import Any

from google.adk.tools.tool_context import ToolContext

from pegas_agent.enums import ActionRequired, ConversationalAct, ToolStatus
from pegas_agent.gates import (
    AGENT_KNOWLEDGE,
    block_message,
    ensure_initial_state,
    has_valid_language,
)
from pegas_agent.planner import plan_tasks
from pegas_agent.registry import get_registry
from pegas_agent.schemas import IntentAnalysis, IntentItem


def build_task_queue_tool(
    intents: list[str],
    tool_context: ToolContext,
    notes: str | None = None,
    conversational_act: str = ConversationalAct.ACTIONABLE,
) -> dict[str, Any]:
    """Analyze extracted intents and organize the prioritized task queue.

    Args:
        intents: List of concrete intent IDs ('general_knowledge',
            'profile_information', 'book_appointment'). Pass [] if the caller
            is hesitating ('let me think', 'emm..') or asking to repeat.
        tool_context: ADK ToolContext with session.state.
        notes: Optional summary or details from the caller utterance.
        conversational_act: One of 'actionable', 'hesitation',
            'repeat_request', 'clarification_needed', 'greeting_or_chitchat'.
    """
    state = tool_context.state
    ensure_initial_state(state)

    if not has_valid_language(state):
        return {
            "status": ToolStatus.ERROR,
            "action_required": ActionRequired.TRANSFER_TO_LANGUAGE_AGENT,
            "message": block_message(AGENT_KNOWLEDGE, state),
        }

    valid_intent_ids = get_registry().valid_intent_ids()
    intent_items: list[IntentItem] = []
    for raw_intent in intents or []:
        cleaned = (raw_intent or "").strip()
        if cleaned not in valid_intent_ids:
            supported_str = ", ".join(sorted(valid_intent_ids))
            return {
                "status": ToolStatus.ERROR,
                "message": (
                    f"Unknown intent '{raw_intent}'. Supported intents are: "
                    f"{supported_str}."
                ),
            }
        intent_items.append(IntentItem(intent=cleaned, notes=notes))

    actions = {act.value for act in ConversationalAct}
    act_val = (
        ConversationalAct(conversational_act)
        if conversational_act in actions
        else ConversationalAct.ACTIONABLE
    )

    if not intent_items and act_val == ConversationalAct.ACTIONABLE:
        act_val = ConversationalAct.CLARIFICATION_NEEDED

    analysis = IntentAnalysis(
        intents=intent_items,
        conversational_act=act_val,
        summary=notes,
    )
    state["intent_analysis"] = analysis.model_dump(mode="json")

    queue = plan_tasks(analysis, state)
    current_task = state.get("current_task")

    if not intent_items and current_task is None:
        return {
            "status": ToolStatus.AWAITING_INTENT,
            "conversational_act": act_val,
            "task_queue": [t.model_dump(mode="json") for t in queue.tasks],
            "current_task": None,
            "next_agent": None,
        }

    next_agent = (
        current_task.get("target_agent")
        if isinstance(current_task, dict)
        else None
    )
    return {
        "status": ToolStatus.OK,
        "conversational_act": act_val,
        "task_queue": [t.model_dump(mode="json") for t in queue.tasks],
        "current_task": current_task,
        "next_agent": next_agent,
        "action_required": ActionRequired.TRANSFER_TO_ORCHESTRATOR,
    }


__all__ = ["build_task_queue_tool"]
