import pytest
from pydantic import ValidationError

from pegas_agent.agents.booking_agent.enums import BookingPhase
from pegas_agent.agents.mfa_agent.enums import MfaPhase, OtpChannel
from pegas_agent.enums import (
    ActionRequired,
    AgentRole,
    AuthStatus,
    ConversationalAct,
    GateType,
    LanguageCode,
    TaskClass,
    TaskStatus,
    ToolStatus,
)
from pegas_agent.schemas import IntentAnalysis, IntentItem, Task, TaskQueue


def test_intent_item_valid():
    item = IntentItem(
        intent="general_knowledge",
        notes="Ask about high-interest savings rates",
    )
    assert item.intent == "general_knowledge"
    assert item.notes == "Ask about high-interest savings rates"


def test_intent_item_rejects_unknown_intent():
    with pytest.raises(ValidationError):
        IntentItem(intent="wire_transfer")


def test_intent_analysis_allows_empty_intents_for_hesitation_or_repeat():
    for act in (
        ConversationalAct.HESITATION,
        ConversationalAct.REPEAT_REQUEST,
        ConversationalAct.CLARIFICATION_NEEDED,
        ConversationalAct.GREETING_OR_CHITCHAT,
    ):
        analysis = IntentAnalysis(
            intents=[],
            conversational_act=act,
            summary="User asked to wait / repeat.",
        )
        assert analysis.intents == []
        assert analysis.conversational_act == act


def test_intent_analysis_multi_intent_actionable():
    analysis = IntentAnalysis(
        intents=[
            IntentItem(intent="book_appointment", notes="Branch 101"),
            IntentItem(intent="general_knowledge", notes="Working hours"),
            IntentItem(intent="profile_information", notes="Check balance"),
        ],
        conversational_act=ConversationalAct.ACTIONABLE,
        summary="Wants hours, balance, and branch 101 appointment.",
    )
    assert len(analysis.intents) == 3
    assert analysis.conversational_act == ConversationalAct.ACTIONABLE


def test_task_and_task_queue_serialization():
    t1 = Task(
        id="task_1_general_knowledge",
        type="general_knowledge",
        task_class=TaskClass.UNRESTRICTED,
        target_agent="knowledge_agent",
        priority=10,
        status=TaskStatus.IN_PROGRESS,
        notes="Mortgage rates",
    )
    queue = TaskQueue(tasks=[t1])
    dumped = queue.model_dump()
    assert dumped["tasks"][0]["id"] == "task_1_general_knowledge"
    assert dumped["tasks"][0]["target_agent"] == "knowledge_agent"


def test_strenum_definitions_match_expected_state_and_tool_values():
    assert set(ActionRequired) == {
        "TRANSFER_TO_LANGUAGE_AGENT",
        "TRANSFER_TO_ORCHESTRATOR",
    }
    assert set(AuthStatus) == {
        "UNVERIFIED",
        "IN_PROGRESS",
        "VERIFIED",
        "LOCKED_OUT",
    }
    assert set(LanguageCode) == {"en", "fr-CA", "ru"}
    assert set(MfaPhase) == {
        "IDENTIFICATION",
        "CHANNEL_SELECTION",
        "OTP_SENT",
        "COMPLETED",
        "LOCKED",
    }
    assert set(OtpChannel) == {"sms", "email"}
    assert set(BookingPhase) == {
        "IDLE",
        "COLLECTING",
        "READY_TO_BOOK",
        "CONFIRMED",
    }
    assert set(TaskClass) == {"unrestricted", "gate", "restricted"}
    assert set(TaskStatus) == {"PENDING", "IN_PROGRESS", "COMPLETED", "FAILED"}
    assert set(AgentRole) == {"gate", "intake", "planner", "specialist"}
    assert set(GateType) == {"language", "mfa"}
    assert ToolStatus.OK == "ok"
    assert ToolStatus.CONFIRMED == "confirmed"
