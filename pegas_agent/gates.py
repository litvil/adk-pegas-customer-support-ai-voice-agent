"""Authorization and mandatory language guardrails for pegas_agent."""

from __future__ import annotations

import copy
from collections.abc import Mapping, MutableMapping
from typing import Any

from pegas_agent.enums import (
    AuthStatus,
    LanguageCode,
    TaskClass,
    TaskStatus,
)
from pegas_agent.registry import get_registry

SUPPORTED_LANGUAGES: frozenset[str] = frozenset(
    lang.value for lang in LanguageCode
)

AGENT_ORCHESTRATOR = "pegas_orchestrator"
AGENT_LANGUAGE = "language_agent"
AGENT_INTENT_ANALYZER = "intent_analyzer_agent"
AGENT_TASK_PLANNER = "task_planner_agent"
AGENT_KNOWLEDGE = "knowledge_agent"
AGENT_MFA = "mfa_agent"
AGENT_PROFILE = "profile_agent"
AGENT_BOOKING = "booking_agent"


def all_sub_agents() -> frozenset[str]:
    """Return the set of all enabled sub-agents from the active registry."""
    return get_registry().all_sub_agent_names()


ALL_SUB_AGENTS: frozenset[str] = all_sub_agents()

MANDATORY_LANGUAGE_TASK: dict[str, Any] = {
    "id": "task_lang",
    "type": "language",
    "task_class": TaskClass.GATE.value,
    "target_agent": AGENT_LANGUAGE,
    "status": TaskStatus.IN_PROGRESS.value,
    "priority": 0,
    "notes": "Mandatory language selection (en, fr-CA, ru)",
}

_CORE_SESSION_STATE: dict[str, Any] = {
    "language": None,
    "active_workflow": MANDATORY_LANGUAGE_TASK["target_agent"],
    "auth_status": AuthStatus.UNVERIFIED.value,
    "customer_id": None,
    "customer_profile": None,
    "intent_analysis": None,
    "task_queue": [copy.deepcopy(MANDATORY_LANGUAGE_TASK)],
    "current_task": copy.deepcopy(MANDATORY_LANGUAGE_TASK),
}


def build_initial_state() -> dict[str, Any]:
    """Return a fresh deep copy of core + registry agent initial state."""
    state = copy.deepcopy(_CORE_SESSION_STATE)
    state.update(get_registry().merged_initial_state())
    return state


INITIAL_SESSION_STATE: dict[str, Any] = build_initial_state()


def ensure_initial_state(state: MutableMapping[str, Any]) -> None:
    """Populate any missing default keys in session.state (e.g. in adk web)."""
    defaults = build_initial_state()
    for key, default_val in defaults.items():
        if key not in state:
            state[key] = default_val


def has_valid_language(state: Mapping[str, Any]) -> bool:
    """Return True iff a supported conversation language is set in state."""
    lang = state.get("language")
    return isinstance(lang, str) and lang in SUPPORTED_LANGUAGES


def allowed_agents(state: Mapping[str, Any]) -> frozenset[str]:
    """Return the set of sub-agents allowed to run for the current state."""
    reg = get_registry()
    if not has_valid_language(state):
        return frozenset({reg.language_gate_agent_name()})

    allowed: set[str] = set(reg.unrestricted_agent_names())
    auth_status = state.get("auth_status", AuthStatus.UNVERIFIED)
    if auth_status == AuthStatus.VERIFIED:
        allowed.update(reg.restricted_agent_names())
    elif auth_status != AuthStatus.LOCKED_OUT:
        allowed.add(reg.mfa_gate_agent_name())

    return frozenset(allowed)


def is_agent_allowed(agent_name: str, state: Mapping[str, Any]) -> bool:
    """Return True if agent_name is permitted under the current session state."""
    if agent_name == AGENT_ORCHESTRATOR:
        return True
    return agent_name in allowed_agents(state)


_BLOCK_MESSAGES: dict[str, dict[str, str]] = {
    "language": {
        LanguageCode.EN: (
            "Please select your preferred language first "
            "(English, Canadian French, or Russian)."
        ),
        LanguageCode.FR_CA: (
            "Veuillez d'abord choisir votre langue préférée "
            "(anglais, français canadien ou russe)."
        ),
        LanguageCode.RU: (
            "Пожалуйста, сначала выберите предпочитаемый язык "
            "(английский, канадский французский или русский)."
        ),
    },
    "locked_out": {
        LanguageCode.EN: (
            "Identity verification is locked due to too many failed OTP "
            "attempts. I can still help with general Pegas Bank questions."
        ),
        LanguageCode.FR_CA: (
            "La vérification d'identité est verrouillée après trop de "
            "tentatives. Je peux toujours répondre aux questions générales."
        ),
        LanguageCode.RU: (
            "Проверка личности заблокирована из-за превышения числа попыток "
            "ввода кода. Я могу помочь с общими вопросами о Pegas Bank."
        ),
    },
    "mfa_required": {
        LanguageCode.EN: (
            "To access your profile or book a branch appointment, we need to "
            "complete two-step identity verification (MFA) first."
        ),
        LanguageCode.FR_CA: (
            "Pour accéder à votre profil ou prendre un rendez-vous en "
            "succursale, nous devons d'abord vérifier votre identité (MFA)."
        ),
        LanguageCode.RU: (
            "Для доступа к профилю или записи в отделение необходимо сначала "
            "пройти двухэтапную проверку личности (MFA)."
        ),
    },
    "already_verified": {
        LanguageCode.EN: "Your identity is already verified.",
        LanguageCode.FR_CA: "Votre identité est déjà vérifiée.",
        LanguageCode.RU: "Ваша личность уже подтверждена.",
    },
}


def block_message(agent_name: str, state: Mapping[str, Any]) -> str:
    """Return a localized explanation of why agent_name is blocked."""
    lang = state.get("language")
    lang_key = lang if lang in SUPPORTED_LANGUAGES else LanguageCode.EN.value

    if not has_valid_language(state):
        return _BLOCK_MESSAGES["language"][lang_key]

    auth_status = state.get("auth_status", AuthStatus.UNVERIFIED)
    if auth_status == AuthStatus.LOCKED_OUT:
        return _BLOCK_MESSAGES["locked_out"][lang_key]

    if (
        agent_name == get_registry().mfa_gate_agent_name()
        and auth_status == AuthStatus.VERIFIED
    ):
        return _BLOCK_MESSAGES["already_verified"][lang_key]

    return _BLOCK_MESSAGES["mfa_required"][lang_key]
