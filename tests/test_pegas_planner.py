from pegas_agent.gates import build_initial_state
from pegas_agent.planner import (
    complete_active_task,
    fail_active_task,
    plan_tasks,
)
from pegas_agent.schemas import IntentAnalysis, IntentItem


def test_plan_tasks_forces_language_when_unset():
    state = build_initial_state()
    queue = plan_tasks(
        analysis=["general_knowledge"],
        state=state,
    )
    assert queue.tasks[0].type == "language"
    assert queue.tasks[0].target_agent == "language_agent"
    assert queue.tasks[0].status == "IN_PROGRESS"
    assert state["current_task"]["type"] == "language"


def test_plan_tasks_empty_intents_returns_empty_queue_without_mfa():
    state = build_initial_state()
    state["language"] = "en"
    analysis = IntentAnalysis(
        intents=[],
        conversational_act="hesitation",
        summary="User said let me think",
    )
    queue = plan_tasks(analysis=analysis, state=state)
    incomplete = [t for t in queue.tasks if t.status != "COMPLETED"]
    assert incomplete == []
    assert state["current_task"] is None


def test_plan_tasks_prioritizes_unrestricted_then_auto_mfa_then_restricted():
    state = build_initial_state()
    state["language"] = "en"
    analysis = IntentAnalysis(
        intents=[
            IntentItem(intent="book_appointment", notes="Branch 101 Friday"),
            IntentItem(intent="general_knowledge", notes="Savings rate"),
            IntentItem(intent="profile_information", notes="Account balance"),
        ],
        conversational_act="actionable",
    )
    queue = plan_tasks(analysis=analysis, state=state)
    incomplete = [t for t in queue.tasks if t.status != "COMPLETED"]
    types = [t.type for t in incomplete]
    assert types == [
        "general_knowledge",
        "mfa",
        "profile_information",
        "book_appointment",
    ]
    agents = [t.target_agent for t in incomplete]
    assert agents == [
        "knowledge_agent",
        "mfa_agent",
        "profile_agent",
        "booking_agent",
    ]
    assert incomplete[0].status == "IN_PROGRESS"
    assert state["current_task"]["type"] == "general_knowledge"
    assert all(t.status == "PENDING" for t in incomplete[1:])


def test_plan_tasks_injects_only_single_mfa_for_multiple_restricted_intents():
    state = build_initial_state()
    state["language"] = "fr-CA"
    queue = plan_tasks(
        analysis=["profile_information", "book_appointment"],
        state=state,
    )
    incomplete = [t for t in queue.tasks if t.status != "COMPLETED"]
    types = [t.type for t in incomplete]
    assert types == ["mfa", "profile_information", "book_appointment"]
    assert types.count("mfa") == 1


def test_plan_tasks_skips_mfa_when_already_verified():
    state = build_initial_state()
    state["language"] = "ru"
    state["auth_status"] = "VERIFIED"
    queue = plan_tasks(
        analysis=["book_appointment", "profile_information"],
        state=state,
    )
    incomplete = [t for t in queue.tasks if t.status != "COMPLETED"]
    types = [t.type for t in incomplete]
    assert types == ["profile_information", "book_appointment"]
    assert "mfa" not in types


def test_plan_tasks_deduplicates_duplicate_intents():
    state = build_initial_state()
    state["language"] = "en"
    analysis = IntentAnalysis(
        intents=[
            IntentItem(intent="general_knowledge", notes="First"),
            IntentItem(intent="general_knowledge", notes="Duplicate"),
        ]
    )
    queue = plan_tasks(analysis=analysis, state=state)
    incomplete = [t for t in queue.tasks if t.status != "COMPLETED"]
    assert len(incomplete) == 1
    assert incomplete[0].notes == "First"


def test_complete_and_fail_active_task_advance_queue():
    state = build_initial_state()
    state["language"] = "en"
    plan_tasks(
        analysis=["general_knowledge", "profile_information"],
        state=state,
    )
    assert state["current_task"]["type"] == "general_knowledge"

    # Complete general_knowledge -> advances to mfa
    next_task = complete_active_task(state, task_type="general_knowledge")
    assert next_task is not None
    assert next_task["type"] == "mfa"
    assert next_task["status"] == "IN_PROGRESS"

    # Complete mfa -> advances to profile_information
    next_task = complete_active_task(state, task_type="mfa")
    assert next_task is not None
    assert next_task["type"] == "profile_information"

    # Fail profile_information -> queue has no remaining incomplete tasks
    next_task = fail_active_task(
        state, task_type="profile_information", reason="Test fail"
    )
    assert next_task is None
