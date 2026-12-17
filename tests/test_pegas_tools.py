from types import SimpleNamespace

from pegas_agent.agents.booking_agent.booking_agent_tools import (
    book_branch_appointment_tool,
    list_bank_branches_tool,
    update_booking_details_tool,
)
from pegas_agent.agents.language_agent.language_agent_tools import (
    save_language_tool,
)
from pegas_agent.agents.mfa_agent.mfa_agent_tools import (
    lookup_customer_profile_tool,
    send_otp_tool,
    update_pii_tool,
    verify_otp_tool,
)
from pegas_agent.agents.profile_agent.profile_agent_tools import (
    get_customer_profile_tool,
)
from pegas_agent.agents.task_planner_agent.task_planner_agent_tools import (
    build_task_queue_tool,
)
from pegas_agent.gates import build_initial_state
from pegas_agent.mocks import store
from pegas_agent.tools import complete_current_task_tool


def _ctx(state=None):
    return SimpleNamespace(
        state=state if state is not None else build_initial_state()
    )


def setup_function():
    store.clear_appointments()


def test_save_language_tool_normalizes_and_advances_workflow():
    ctx = _ctx()
    res = save_language_tool("French Canadian", ctx)
    assert res["status"] == "ok"
    assert res["language"] == "fr-CA"
    assert ctx.state["language"] == "fr-CA"
    assert ctx.state["active_workflow"] == "idle"
    assert ctx.state["current_task"] is None

    assert save_language_tool("ru", ctx)["language"] == "ru"
    assert save_language_tool("English", ctx)["language"] == "en"

    bad = save_language_tool("Spanish", ctx)
    assert bad["status"] == "error"


def test_build_task_queue_tool_handles_hesitation_and_actionable_intents():
    ctx = _ctx()
    save_language_tool("en", ctx)

    # Hesitation / empty intents keeps queue empty without MFA
    wait_res = build_task_queue_tool(
        intents=[],
        tool_context=ctx,
        notes="User said let me think",
        conversational_act="hesitation",
    )
    assert wait_res["status"] == "awaiting_intent"
    assert ctx.state["current_task"] is None

    # Actionable multi-intent queues general_knowledge -> mfa -> profile -> booking
    plan_res = build_task_queue_tool(
        intents=[
            "book_appointment",
            "general_knowledge",
            "profile_information",
        ],
        tool_context=ctx,
        notes="Wants rates, balances, and branch 101 booking",
        conversational_act="actionable",
    )
    assert plan_res["status"] == "ok"
    incomplete = [
        t for t in plan_res["task_queue"] if t["status"] != "COMPLETED"
    ]
    types = [t["type"] for t in incomplete]
    assert types == [
        "general_knowledge",
        "mfa",
        "profile_information",
        "book_appointment",
    ]
    assert ctx.state["current_task"]["type"] == "general_knowledge"
    assert ctx.state["active_workflow"] == "knowledge_agent"


def test_end_to_end_mfa_profile_and_booking_tools():
    ctx = _ctx()
    save_language_tool("en", ctx)
    build_task_queue_tool(
        intents=[
            "general_knowledge",
            "profile_information",
            "book_appointment",
        ],
        tool_context=ctx,
        notes="Full flow",
        conversational_act="actionable",
    )

    # Complete general_knowledge task
    comp1 = complete_current_task_tool(
        tool_context=ctx, summary="Shared working hours"
    )
    assert comp1["status"] == "completed"
    assert ctx.state["current_task"]["type"] == "mfa"
    assert ctx.state["active_workflow"] == "mfa_agent"

    # Step 1 MFA: collect PII & lookup customer
    pii_res = update_pii_tool(
        tool_context=ctx,
        dob="1988-05-12",
        phone="416-555-0100",
        postal_code="M5V 2T6",
    )
    assert pii_res["ready_for_lookup"] is True
    assert ctx.state["mfa_phase"] == "IDENTIFICATION"

    lookup_res = lookup_customer_profile_tool(ctx)
    assert lookup_res["status"] == "found"
    assert ctx.state["mfa_phase"] == "CHANNEL_SELECTION"
    assert ctx.state["auth_status"] == "IN_PROGRESS"

    # Step 2 MFA: select channel & send OTP
    otp_send = send_otp_tool("sms", ctx)
    assert otp_send["status"] == "otp_sent"
    assert ctx.state["mfa_phase"] == "OTP_SENT"

    # Mid-MFA PII correction rewinds mfa_phase to IDENTIFICATION
    rewind_res = update_pii_tool(tool_context=ctx, postal_code="H2X 1Y4")
    assert rewind_res["rewound_to_identification"] is True
    assert ctx.state["mfa_phase"] == "IDENTIFICATION"

    # Restore Alex's postal code, lookup, and send OTP via email
    update_pii_tool(tool_context=ctx, postal_code="M5V 2T6")
    lookup_customer_profile_tool(ctx)
    send_otp_tool("email", ctx)
    assert ctx.state["mfa_phase"] == "OTP_SENT"

    # Short OTP triggers VAD pause safeguard without burning an attempt
    short_res = verify_otp_tool("123", ctx)
    assert short_res["status"] == "incomplete_code"
    assert ctx.state["otp_attempts"] == 0

    # Valid 6-digit OTP marks VERIFIED and auto-advances queue from mfa -> profile
    verify_res = verify_otp_tool("123456", ctx)
    assert verify_res["status"] == "verified"
    assert ctx.state["auth_status"] == "VERIFIED"
    assert ctx.state["mfa_phase"] == "COMPLETED"
    assert ctx.state["current_task"]["type"] == "profile_information"
    assert ctx.state["active_workflow"] == "profile_agent"

    # Profile tool
    prof_res = get_customer_profile_tool(ctx)
    assert prof_res["status"] == "ok"
    assert prof_res["profile"]["full_name"] == "Alex Rivard"
    complete_current_task_tool(tool_context=ctx, summary="Shared profile")
    assert ctx.state["current_task"]["type"] == "book_appointment"

    # Booking tools
    branches = list_bank_branches_tool(ctx)
    assert branches["status"] == "ok"
    assert len(branches["branches"]) == 3

    upd_book = update_booking_details_tool(
        tool_context=ctx,
        branch_number="#101",
        date="2025-06-02",
        time="14:00",
    )
    assert upd_book["ready_to_book"] is True

    book_res = book_branch_appointment_tool(
        tool_context=ctx,
        branch_number="101",
        date="2025-06-02",
        time="14:00",
    )
    assert book_res["status"] == "confirmed"
    assert book_res["appointment"]["full_name"] == "Alex Rivard"
    assert book_res["appointment"]["branch_number"] == "101"
    # Queue is now completely finished!
    assert ctx.state["current_task"] is None


def test_verify_otp_three_strikes_locks_out():
    ctx = _ctx()
    save_language_tool("en", ctx)
    build_task_queue_tool(
        intents=["profile_information"],
        tool_context=ctx,
        notes="Profile",
        conversational_act="actionable",
    )
    update_pii_tool(
        tool_context=ctx,
        dob="1988-05-12",
        phone="416-555-0100",
        postal_code="M5V 2T6",
    )
    lookup_customer_profile_tool(ctx)
    send_otp_tool("sms", ctx)

    r1 = verify_otp_tool("000001", ctx)
    assert r1["status"] == "invalid_code"
    assert r1["attempts_remaining"] == 2

    r2 = verify_otp_tool("000002", ctx)
    assert r2["status"] == "invalid_code"
    assert r2["attempts_remaining"] == 1

    r3 = verify_otp_tool("000003", ctx)
    assert r3["status"] == "locked_out"
    assert ctx.state["auth_status"] == "LOCKED_OUT"
    assert ctx.state["mfa_phase"] == "LOCKED"


def test_build_task_queue_and_complete_task_with_adk_state_object():
    """Verify tools mutate real google.adk.sessions.state.State instances."""
    from google.adk.sessions.state import State

    adk_state = State(value=build_initial_state(), delta={})
    ctx = _ctx(adk_state)

    save_language_tool("en", ctx)
    assert adk_state["language"] == "en"
    assert adk_state["active_workflow"] == "idle"

    res = build_task_queue_tool(
        intents=["general_knowledge"],
        tool_context=ctx,
        notes="Caller is asking for branch number in Toronto.",
        conversational_act="actionable",
    )
    assert res["status"] == "ok"
    assert res["current_task"] is not None
    assert res["current_task"]["type"] == "general_knowledge"
    assert res["next_agent"] == "knowledge_agent"
    assert adk_state["current_task"]["type"] == "general_knowledge"
    assert adk_state["active_workflow"] == "knowledge_agent"
    for item in adk_state["task_queue"]:
        assert type(item["task_class"]) is str
        assert type(item["status"]) is str

    comp = complete_current_task_tool(
        tool_context=ctx,
        summary="Provided Toronto branch #101 and #303.",
    )
    assert comp["status"] == "completed"
    assert comp["next_task"] is None
    assert len(comp["task_queue"]) == 2
    assert comp["task_queue"][1]["status"] == "COMPLETED"
    assert adk_state["current_task"] is None
    assert adk_state["active_workflow"] == "idle"
