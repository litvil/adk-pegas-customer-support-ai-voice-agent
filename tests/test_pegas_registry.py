"""Unit tests for the Pegas Bank Agents & Intents Registry."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from google.adk.agents import Agent
from pydantic import ValidationError

from pegas_agent.agents import build_pegas_agent, build_specialist_agent
from pegas_agent.agents.intent_analyzer_agent.system_instructions import (
    build_intent_analyzer_instruction,
)
from pegas_agent.agents.language_agent.language_agent_tools import (
    save_language_tool,
)
from pegas_agent.agents.pegas_orchestrator.system_instructions import (
    build_orchestrator_instruction,
)
from pegas_agent.agents.task_planner_agent.system_instructions import (
    build_task_planner_instruction,
)
from pegas_agent.agents.task_planner_agent.task_planner_agent_tools import (
    build_task_queue_tool,
)
from pegas_agent.gates import (
    allowed_agents,
    build_initial_state,
    is_agent_allowed,
)
from pegas_agent.planner import plan_tasks
from pegas_agent.registry import (
    AgentRegistry,
    AgentSpec,
    IntentSpec,
    get_registry,
    load_registry,
    set_registry,
)
from pegas_agent.schemas import IntentItem


def build_dummy_cards_agent(model: str = "") -> Agent:
    """Dummy specialist agent builder used by registry tests."""
    return build_specialist_agent(
        name="cards_agent",
        model=model,
        description="Handles card lock and replacement requests.",
        instruction="Assist the caller with their Pegas Bank credit/debit card.",
    )


def teardown_function():
    """Always reset the singleton registry after each test."""
    set_registry(None)


def test_default_registry_loads_and_matches_builtin_agents():
    reg = load_registry()
    assert reg.all_sub_agent_names() == frozenset(
        {
            "language_agent",
            "intent_analyzer_agent",
            "task_planner_agent",
            "knowledge_agent",
            "mfa_agent",
            "profile_agent",
            "booking_agent",
        }
    )
    assert reg.valid_intent_ids() == frozenset(
        {
            "general_knowledge",
            "profile_information",
            "book_appointment",
        }
    )
    assert reg.valid_task_types() == frozenset(
        {
            "language",
            "general_knowledge",
            "mfa",
            "profile_information",
            "book_appointment",
        }
    )


def test_registry_validation_rejects_duplicate_agents_and_intents():
    base = load_registry().model_dump()

    # Duplicate agent name
    dup_agent_data = {
        "agents": base["agents"]
        + [
            {
                "name": "knowledge_agent",
                "role": "specialist",
                "builder": "pegas_agent.agents.knowledge_agent:build_knowledge_agent",
                "intents": [],
            }
        ]
    }
    with pytest.raises(ValidationError, match="Duplicate agent name"):
        AgentRegistry.model_validate(dup_agent_data)

    # Duplicate intent ID
    dup_intent_data = {
        "agents": base["agents"]
        + [
            {
                "name": "extra_agent",
                "role": "specialist",
                "builder": "pegas_agent.agents.knowledge_agent:build_knowledge_agent",
                "intents": [
                    {
                        "id": "general_knowledge",
                        "task_class": "unrestricted",
                        "priority": 11,
                    }
                ],
            }
        ]
    }
    with pytest.raises(ValidationError, match="Duplicate intent id"):
        AgentRegistry.model_validate(dup_intent_data)


def test_registry_validation_enforces_priority_bounds_relative_to_gates():
    base = load_registry().model_dump()

    # Unrestricted intent with priority >= MFA (20) must fail
    bad_unrestricted = {
        "agents": base["agents"]
        + [
            {
                "name": "faq_agent",
                "role": "specialist",
                "builder": "pegas_agent.agents.knowledge_agent:build_knowledge_agent",
                "intents": [
                    {
                        "id": "branch_faq",
                        "task_class": "unrestricted",
                        "priority": 25,
                    }
                ],
            }
        ]
    }
    with pytest.raises(ValidationError, match="Unrestricted intent"):
        AgentRegistry.model_validate(bad_unrestricted)

    # Restricted intent with priority <= MFA (20) must fail
    bad_restricted = {
        "agents": base["agents"]
        + [
            {
                "name": "wire_agent",
                "role": "specialist",
                "builder": "pegas_agent.agents.profile_agent:build_profile_agent",
                "intents": [
                    {
                        "id": "wire_transfer",
                        "task_class": "restricted",
                        "priority": 15,
                    }
                ],
            }
        ]
    }
    with pytest.raises(ValidationError, match="Restricted intent"):
        AgentRegistry.model_validate(bad_restricted)


def test_dynamic_agent_with_multiple_intents_plugs_into_entire_stack():
    reg = get_registry().model_copy(deep=True)
    reg.agents.append(
        AgentSpec(
            name="cards_agent",
            role="specialist",
            builder="tests.test_pegas_registry:build_dummy_cards_agent",
            initial_state={"card_action_draft": None},
            intents=[
                IntentSpec(
                    id="card_perks_faq",
                    title="Card Perks FAQ",
                    task_class="unrestricted",
                    priority=12,
                    description="questions about credit card travel perks.",
                ),
                IntentSpec(
                    id="lock_or_replace_card",
                    title="Lock or Replace Card",
                    task_class="restricted",
                    priority=32,
                    description="requests to lock or replace a lost card.",
                ),
            ],
        )
    )
    set_registry(reg)

    # 1. Initial state merges cards_agent initial_state
    state = build_initial_state()
    assert "card_action_draft" in state
    assert state["card_action_draft"] is None

    # 2. Schema validation accepts both new intents
    item1 = IntentItem(intent="card_perks_faq")
    item2 = IntentItem(intent="lock_or_replace_card")
    assert item1.intent == "card_perks_faq"
    assert item2.intent == "lock_or_replace_card"

    # 3. Gates treat cards_agent as restricted because one of its intents is restricted
    state["language"] = "en"
    assert is_agent_allowed("cards_agent", state) is False
    state["auth_status"] = "VERIFIED"
    assert is_agent_allowed("cards_agent", state) is True
    assert "cards_agent" in allowed_agents(state)

    # 4. Planner and build_task_queue_tool order unrestricted -> MFA -> restricted
    ctx = SimpleNamespace(state=build_initial_state())
    save_language_tool("en", ctx)
    res = build_task_queue_tool(
        intents=["lock_or_replace_card", "card_perks_faq"],
        tool_context=ctx,
        notes="Ask perks then lock card",
    )
    assert res["status"] == "ok"
    incomplete = [
        t for t in res["task_queue"] if t["status"] != "COMPLETED"
    ]
    assert [t["type"] for t in incomplete] == [
        "card_perks_faq",
        "mfa",
        "lock_or_replace_card",
    ]
    assert incomplete[0]["target_agent"] == "cards_agent"
    assert incomplete[2]["target_agent"] == "cards_agent"
    assert ctx.state["active_workflow"] == "cards_agent"

    # Direct planner check
    queue = plan_tasks(
        analysis=["lock_or_replace_card", "general_knowledge"],
        state=ctx.state,
    )
    assert any(t.type == "lock_or_replace_card" for t in queue.tasks)

    # 5. Orchestrator & sub-agent instructions and hierarchy include cards_agent
    orch_inst = build_orchestrator_instruction()
    intake_inst = build_intent_analyzer_instruction()
    planner_inst = build_task_planner_instruction()
    assert "cards_agent" in orch_inst
    assert "lock_or_replace_card" in intake_inst
    assert "card_perks_faq" in planner_inst

    root = build_pegas_agent()
    sub_names = {a.name for a in root.sub_agents}
    assert "cards_agent" in sub_names
