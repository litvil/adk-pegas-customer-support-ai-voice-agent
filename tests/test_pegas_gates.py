from types import SimpleNamespace

import pytest

from pegas_agent.gates import (
    ALL_SUB_AGENTS,
    allowed_agents,
    block_message,
    build_initial_state,
    ensure_initial_state,
    is_agent_allowed,
)
from pegas_agent.gates_callbacks import (
    guard_after_model,
    guard_agent_access,
    guard_tool_access,
    sanitize_model_text,
)


def test_mandatory_language_gate_blocks_all_other_subagents_when_unset():
    for lang in (None, "", "es", "de"):
        for auth in ("UNVERIFIED", "IN_PROGRESS", "VERIFIED", "LOCKED_OUT"):
            state = {"language": lang, "auth_status": auth}
            allowed = allowed_agents(state)
            assert allowed == frozenset({"language_agent"})
            for agent_name in ALL_SUB_AGENTS - {"language_agent"}:
                assert is_agent_allowed(agent_name, state) is False
                msg = block_message(agent_name, state)
                assert "language" in msg.lower()


@pytest.mark.parametrize("lang", ["en", "fr-CA", "ru"])
def test_allowed_agents_when_language_set_and_unverified(lang):
    state = {"language": lang, "auth_status": "UNVERIFIED"}
    assert allowed_agents(state) == frozenset(
        {
            "language_agent",
            "intent_analyzer_agent",
            "task_planner_agent",
            "knowledge_agent",
            "mfa_agent",
        }
    )
    assert is_agent_allowed("profile_agent", state) is False
    assert is_agent_allowed("booking_agent", state) is False


@pytest.mark.parametrize("lang", ["en", "fr-CA", "ru"])
def test_allowed_agents_when_language_set_and_verified(lang):
    state = {"language": lang, "auth_status": "VERIFIED"}
    assert allowed_agents(state) == frozenset(
        {
            "language_agent",
            "intent_analyzer_agent",
            "task_planner_agent",
            "knowledge_agent",
            "profile_agent",
            "booking_agent",
        }
    )
    assert is_agent_allowed("profile_agent", state) is True
    assert is_agent_allowed("booking_agent", state) is True
    assert is_agent_allowed("mfa_agent", state) is False


def test_allowed_agents_when_locked_out():
    state = {"language": "en", "auth_status": "LOCKED_OUT"}
    assert allowed_agents(state) == frozenset(
        {
            "language_agent",
            "intent_analyzer_agent",
            "task_planner_agent",
            "knowledge_agent",
        }
    )
    assert is_agent_allowed("mfa_agent", state) is False
    assert is_agent_allowed("profile_agent", state) is False
    assert is_agent_allowed("booking_agent", state) is False


def test_guard_callbacks_seed_state_and_block_unauthorized_transfers():
    empty_state: dict = {}
    ctx = SimpleNamespace(state=empty_state)
    content = guard_agent_access("profile_agent", ctx)
    # Seeded default state and blocked profile_agent because language is None
    assert empty_state["auth_status"] == "UNVERIFIED"
    assert content is not None
    assert "language" in content.parts[0].text.lower()

    # Tool callback for transfer_to_agent before language is set
    transfer_tool = SimpleNamespace(name="transfer_to_agent")
    tool_ctx = SimpleNamespace(state=empty_state)
    blocked = guard_tool_access(
        "pegas_orchestrator",
        transfer_tool,
        {"agent_name": "knowledge_agent"},
        tool_ctx,
    )
    assert blocked is not None
    assert blocked["status"] == "error"
    assert blocked["action_required"] == "TRANSFER_TO_LANGUAGE_AGENT"

    allowed = guard_tool_access(
        "pegas_orchestrator",
        transfer_tool,
        {"agent_name": "language_agent"},
        tool_ctx,
    )
    assert allowed is None


def test_ensure_initial_state_preserves_existing_keys():
    s = {"language": "fr-CA"}
    ensure_initial_state(s)
    assert s["language"] == "fr-CA"
    assert s["auth_status"] == "UNVERIFIED"
    assert s["mfa_phase"] == "IDENTIFICATION"
    assert build_initial_state()["language"] is None


def test_sanitize_model_text_strips_stray_bpe_tokens_and_keeps_supported_scripts():
    raw = (
        "In Toronto, Pegas Bank has Branch #101 in Downtown Toronto at "
        "100 King St W and Branch #303 in North York Centre at 5000 Yonge St. നാ"
    )
    assert sanitize_model_text(raw) == (
        "In Toronto, Pegas Bank has Branch #101 in Downtown Toronto at "
        "100 King St W and Branch #303 in North York Centre at 5000 Yonge St."
    )
    assert (
        sanitize_model_text("Veuillez choisir votre langue préférée.")
        == "Veuillez choisir votre langue préférée."
    )
    assert (
        sanitize_model_text("Пожалуйста, выберите язык.")
        == "Пожалуйста, выберите язык."
    )


def test_guard_after_model_sanitizes_parts_and_injects_pending_summary():
    # 1. Strips stray Malayalam token when text part is present
    part = SimpleNamespace(
        text="Branch #101 is at 100 King St W. നാ",
        thought=False,
        function_call=None,
    )
    resp = SimpleNamespace(content=SimpleNamespace(parts=[part]))
    ctx = SimpleNamespace(state={"_pending_task_summary": "Branch #101"})
    guard_after_model("knowledge_agent", ctx, resp)
    assert part.text == "Branch #101 is at 100 King St W."
    assert ctx.state["_pending_task_summary"] is None

    # 2. Injects _pending_task_summary when transfer_to_agent has no text part
    transfer_part = SimpleNamespace(
        text=None,
        thought=False,
        function_call=SimpleNamespace(name="transfer_to_agent"),
    )
    resp2 = SimpleNamespace(content=SimpleNamespace(parts=[transfer_part]))
    ctx2 = SimpleNamespace(
        state={
            "_pending_task_summary": (
                "Provided Toronto branch info (#101 and #303). നാ"
            )
        }
    )
    guard_after_model("knowledge_agent", ctx2, resp2)
    assert len(resp2.content.parts) == 2
    assert (
        resp2.content.parts[0].text
        == "Provided Toronto branch info (#101 and #303)."
    )
    assert ctx2.state["_pending_task_summary"] is None

    # 3. Live audio already spoke the answer, so do not inject it again
    audio_part = SimpleNamespace(
        text=None,
        thought=False,
        function_call=SimpleNamespace(name="transfer_to_agent"),
        inline_data=SimpleNamespace(
            data=b"pcm",
            mime_type="audio/pcm;rate=24000",
        ),
    )
    resp3 = SimpleNamespace(content=SimpleNamespace(parts=[audio_part]))
    ctx3 = SimpleNamespace(
        state={"_pending_task_summary": "The daily limit is $10,000."}
    )
    guard_after_model("knowledge_agent", ctx3, resp3)
    assert len(resp3.content.parts) == 1
    assert ctx3.state["_pending_task_summary"] is None
