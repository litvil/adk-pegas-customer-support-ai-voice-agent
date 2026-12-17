from google.genai import types as genai_types

from pegas_agent.agent import build_pegas_agent, root_agent
from pegas_agent.config import (
    get_generate_content_config,
    get_live_model,
    get_live_thinking_level,
    get_model,
    live_thinking_scope,
)


def test_pegas_root_agent_importable_and_hierarchy_complete():
    assert root_agent is not None
    assert root_agent.name == "pegas_orchestrator"
    names = {a.name for a in root_agent.sub_agents}
    assert names == {
        "language_agent",
        "intent_analyzer_agent",
        "knowledge_agent",
        "mfa_agent",
        "profile_agent",
        "booking_agent",
    }
    for sub in root_agent.sub_agents:
        assert sub.disallow_transfer_to_peers is True

    intent_sub = next(
        a for a in root_agent.sub_agents if a.name == "intent_analyzer_agent"
    )
    planner_names = {a.name for a in intent_sub.sub_agents}
    assert planner_names == {"task_planner_agent"}


def test_pegas_agent_dual_model_resolution_for_text_and_live():
    # Default root_agent resolves canonical_model to MODEL (text) and
    # canonical_live_model to LIVE_MODEL (gemini-3.8-live)
    assert root_agent.canonical_model.model == get_model()
    assert root_agent.canonical_live_model.model == get_live_model()
    assert get_live_model() == "gemini-3.8-live"

    # Dedicated live server agent explicitly binds gemini-3.8-live
    live_root = build_pegas_agent(model=get_live_model())
    assert live_root.model == "gemini-3.8-live"
    for sub in live_root.sub_agents:
        assert sub.model == "gemini-3.8-live"


def test_pegas_agents_module_exports_all_agents_and_builders():
    from pegas_agent import agents

    expected_agents = [
        agents.pegas_orchestrator,
        agents.language_agent,
        agents.intent_analyzer_agent,
        agents.task_planner_agent,
        agents.knowledge_agent,
        agents.mfa_agent,
        agents.profile_agent,
        agents.booking_agent,
    ]
    assert all(a is not None for a in expected_agents)
    assert {a.name for a in expected_agents} == {
        "pegas_orchestrator",
        "language_agent",
        "intent_analyzer_agent",
        "task_planner_agent",
        "knowledge_agent",
        "mfa_agent",
        "profile_agent",
        "booking_agent",
    }

    expected_builders = [
        agents.build_pegas_agent,
        agents.build_language_agent,
        agents.build_intent_analyzer_agent,
        agents.build_task_planner_agent,
        agents.build_knowledge_agent,
        agents.build_mfa_agent,
        agents.build_profile_agent,
        agents.build_booking_agent,
    ]
    assert all(callable(b) for b in expected_builders)


def test_main_text_and_main_pegas_apps_importable():
    import main_pegas
    import main_text

    assert main_pegas.app is not None
    assert main_text.app is not None


def test_pegas_agents_configure_low_thinking_level_by_default():
    cfg = get_generate_content_config()
    assert cfg is not None
    assert cfg.thinking_config is not None
    assert cfg.thinking_config.thinking_level == genai_types.ThinkingLevel.LOW
    assert get_generate_content_config("NONE") is None
    disabled_cfg = get_generate_content_config("DISABLED")
    assert disabled_cfg is not None
    assert disabled_cfg.thinking_config.thinking_budget == 0

    for sub in [root_agent, *root_agent.sub_agents]:
        assert sub.generate_content_config is not None
        assert (
            sub.generate_content_config.thinking_config.thinking_level
            == genai_types.ThinkingLevel.LOW
        )


def _walk_agents(agent):
    yield agent
    for child in getattr(agent, "sub_agents", None) or []:
        yield from _walk_agents(child)


def test_live_model_tree_uses_live_thinking_level(monkeypatch):
    monkeypatch.delenv("LIVE_THINKING_LEVEL", raising=False)
    assert get_live_thinking_level() == "NONE"
    live_root = build_pegas_agent(model=get_live_model())
    for agent in _walk_agents(live_root):
        cfg = agent.generate_content_config
        assert cfg is None or cfg.thinking_config is None

    monkeypatch.setenv("LIVE_THINKING_LEVEL", "HIGH")
    monkeypatch.setenv("ADK_THINKING_LEVEL", "LOW")
    configured = build_pegas_agent(model=get_live_model())
    for agent in _walk_agents(configured):
        cfg = agent.generate_content_config
        assert cfg is not None
        assert (
            cfg.thinking_config.thinking_level == genai_types.ThinkingLevel.HIGH
        )

    with live_thinking_scope():
        assert get_generate_content_config("LOW") is not None
        assert (
            get_generate_content_config("LOW").thinking_config.thinking_level
            == genai_types.ThinkingLevel.HIGH
        )
    text_cfg = get_generate_content_config()
    assert (
        text_cfg.thinking_config.thinking_level == genai_types.ThinkingLevel.LOW
    )
