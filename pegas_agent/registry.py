"""Central Agents & Intents Registry loader, validator, and prompt renderer."""

from __future__ import annotations

import copy
import importlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator

from pegas_agent.enums import (
    AgentRole,
    AuthStatus,
    GateType,
    TaskClass,
)

TaskClassLiteral = TaskClass
AgentRoleLiteral = AgentRole
GateTypeLiteral = GateType

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parent / "registry.yaml"


class IntentSpec(BaseModel):
    """Specification of a single intent or gate task served by an agent."""

    id: str
    title: str | None = None
    task_class: TaskClass
    priority: int
    user_intent: bool = True
    description: str = ""
    catalog_bullets: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_intent(self) -> IntentSpec:
        cleaned = self.id.strip()
        if not cleaned:
            raise ValueError("Intent id must not be empty.")
        self.id = cleaned
        if self.task_class == TaskClass.GATE and self.user_intent:
            raise ValueError(
                f"Gate task '{self.id}' must set user_intent=False."
            )
        return self


class AgentSpec(BaseModel):
    """Specification of a registered sub-agent and the intents it serves."""

    name: str
    role: AgentRole = AgentRole.SPECIALIST
    gate_type: GateType | None = None
    builder: str
    orchestrator_sub_agent: bool = True
    enabled: bool = True
    initial_state: dict[str, Any] = Field(default_factory=dict)
    intents: list[IntentSpec] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_agent(self) -> AgentSpec:
        cleaned_name = self.name.strip()
        if not cleaned_name:
            raise ValueError("Agent name must not be empty.")
        self.name = cleaned_name
        if ":" not in self.builder:
            raise ValueError(
                f"Agent '{self.name}' builder '{self.builder}' must be in "
                "'module.path:callable_name' format."
            )
        if self.role == AgentRole.GATE and self.gate_type is None:
            raise ValueError(
                f"Gate agent '{self.name}' must specify gate_type "
                "('language' or 'mfa')."
            )
        return self

    @property
    def is_restricted(self) -> bool:
        """Return True if this specialist agent serves any restricted intent."""
        return any(i.task_class == TaskClass.RESTRICTED for i in self.intents)


class AgentRegistry(BaseModel):
    """Validated collection of all registered agents and intents."""

    agents: list[AgentSpec] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_registry(self) -> AgentRegistry:
        seen_agents: set[str] = set()
        seen_intents: set[str] = set()
        mfa_priority: int | None = None
        lang_priority: int | None = None

        for agent in self.agents:
            if agent.name in seen_agents:
                raise ValueError(f"Duplicate agent name '{agent.name}'.")
            seen_agents.add(agent.name)

            for intent in agent.intents:
                if intent.id in seen_intents:
                    raise ValueError(f"Duplicate intent id '{intent.id}'.")
                seen_intents.add(intent.id)
                if (
                    agent.gate_type == GateType.MFA
                    and intent.task_class == TaskClass.GATE
                ):
                    mfa_priority = intent.priority
                if (
                    agent.gate_type == GateType.LANGUAGE
                    and intent.task_class == TaskClass.GATE
                ):
                    lang_priority = intent.priority

        for agent in self.agents:
            for intent in agent.intents:
                if (
                    lang_priority is not None
                    and intent.task_class != TaskClass.GATE
                    and intent.priority <= lang_priority
                ):
                    raise ValueError(
                        f"Intent '{intent.id}' priority ({intent.priority}) "
                        f"must be > language gate priority ({lang_priority})."
                    )
                if mfa_priority is not None:
                    if (
                        intent.task_class == TaskClass.UNRESTRICTED
                        and intent.priority >= mfa_priority
                    ):
                        raise ValueError(
                            f"Unrestricted intent '{intent.id}' priority "
                            f"({intent.priority}) must be < MFA gate priority "
                            f"({mfa_priority})."
                        )
                    if (
                        intent.task_class == TaskClass.RESTRICTED
                        and intent.priority <= mfa_priority
                    ):
                        raise ValueError(
                            f"Restricted intent '{intent.id}' priority "
                            f"({intent.priority}) must be > MFA gate priority "
                            f"({mfa_priority})."
                        )
        return self

    def enabled_agents(self) -> list[AgentSpec]:
        """Return all enabled AgentSpecs in registration order."""
        return [a for a in self.agents if a.enabled]

    def get_agent(self, name: str) -> AgentSpec | None:
        """Return the enabled AgentSpec for name, or None."""
        for agent in self.enabled_agents():
            if agent.name == name:
                return agent
        return None

    def all_sub_agent_names(self) -> frozenset[str]:
        """Return the set of all enabled sub-agent names."""
        return frozenset(a.name for a in self.enabled_agents())

    def user_intent_specs(self) -> list[tuple[AgentSpec, IntentSpec]]:
        """Return (AgentSpec, IntentSpec) pairs for enabled user intents."""
        pairs: list[tuple[AgentSpec, IntentSpec]] = []
        for agent in self.enabled_agents():
            for intent in agent.intents:
                if intent.user_intent:
                    pairs.append((agent, intent))
        pairs.sort(key=lambda item: item[1].priority)
        return pairs

    def valid_intent_ids(self) -> frozenset[str]:
        """Return all valid user-facing intent IDs."""
        return frozenset(
            intent.id for _, intent in self.user_intent_specs()
        )

    def valid_task_types(self) -> frozenset[str]:
        """Return all valid task queue types (gate tasks + user intents)."""
        return frozenset(
            intent.id
            for agent in self.enabled_agents()
            for intent in agent.intents
        )

    def task_metadata(
        self,
    ) -> dict[str, tuple[TaskClass, int, str]]:
        """Return mapping of task_type -> (task_class, priority, agent_name)."""
        meta: dict[str, tuple[TaskClass, int, str]] = {}
        for agent in self.enabled_agents():
            for intent in agent.intents:
                meta[intent.id] = (
                    intent.task_class,
                    intent.priority,
                    agent.name,
                )
        return meta

    def unrestricted_intent_ids(self) -> frozenset[str]:
        """Return user intent IDs with task_class == 'unrestricted'."""
        return frozenset(
            intent.id
            for _, intent in self.user_intent_specs()
            if intent.task_class == TaskClass.UNRESTRICTED
        )

    def restricted_intent_ids(self) -> frozenset[str]:
        """Return user intent IDs with task_class == 'restricted'."""
        return frozenset(
            intent.id
            for _, intent in self.user_intent_specs()
            if intent.task_class == TaskClass.RESTRICTED
        )

    def unrestricted_agent_names(self) -> frozenset[str]:
        """Return sub-agents allowed whenever language is set."""
        names: set[str] = set()
        for agent in self.enabled_agents():
            if (
                (
                    agent.role == AgentRole.GATE
                    and agent.gate_type == GateType.LANGUAGE
                )
                or agent.role in (AgentRole.INTAKE, AgentRole.PLANNER)
                or (
                    agent.role == AgentRole.SPECIALIST
                    and not agent.is_restricted
                )
            ):
                names.add(agent.name)
        return frozenset(names)

    def restricted_agent_names(self) -> frozenset[str]:
        """Return specialist sub-agents that require auth_status == VERIFIED."""
        return frozenset(
            agent.name
            for agent in self.enabled_agents()
            if agent.role == AgentRole.SPECIALIST and agent.is_restricted
        )

    def language_gate_agent_name(self) -> str:
        """Return the name of the language gate sub-agent."""
        for agent in self.enabled_agents():
            if (
                agent.role == AgentRole.GATE
                and agent.gate_type == GateType.LANGUAGE
            ):
                return agent.name
        return "language_agent"

    def mfa_gate_agent_name(self) -> str:
        """Return the name of the MFA gate sub-agent."""
        for agent in self.enabled_agents():
            if (
                agent.role == AgentRole.GATE
                and agent.gate_type == GateType.MFA
            ):
                return agent.name
        return "mfa_agent"

    def merged_initial_state(self) -> dict[str, Any]:
        """Merge initial_state dicts declared by all enabled agents."""
        merged: dict[str, Any] = {}
        for agent in self.enabled_agents():
            for key, val in agent.initial_state.items():
                merged[key] = copy.deepcopy(val)
        return merged

    @staticmethod
    def load_builder(agent_spec: AgentSpec) -> Callable[..., Any]:
        """Dynamically import and return the builder callable for agent_spec."""
        module_path, func_name = agent_spec.builder.split(":", 1)
        module = importlib.import_module(module_path)
        builder = getattr(module, func_name, None)
        if not callable(builder):
            raise TypeError(
                f"Builder '{agent_spec.builder}' for agent "
                f"'{agent_spec.name}' is not callable."
            )
        return builder

    def build_orchestrator_sub_agents(self, model: str = "") -> list[Any]:
        """Instantiate all enabled sub-agents attached to the orchestrator."""
        instances: list[Any] = []
        for spec in self.enabled_agents():
            if not spec.orchestrator_sub_agent:
                continue
            builder = self.load_builder(spec)
            instances.append(builder(model=model))
        return instances

    def render_supported_operations_catalog(self) -> str:
        """Render the numbered SUPPORTED PEGAS BANK OPERATIONS catalog."""
        lines: list[str] = []
        for idx, (_, intent) in enumerate(self.user_intent_specs(), start=1):
            auth_label = (
                "requires MFA verification"
                if intent.task_class == TaskClass.RESTRICTED
                else "no verification required"
            )
            title = intent.title or intent.id.replace("_", " ").title()
            lines.append(f"{idx}. {title} (`{intent.id}` - {auth_label}):")
            if intent.catalog_bullets:
                for bullet in intent.catalog_bullets:
                    lines.append(f"   - {bullet}")
            elif intent.description:
                lines.append(f"   - {intent.description}")
        return "\n".join(lines) + "\n"

    def render_intent_extraction_bullets(self) -> str:
        """Render bullet definitions for intent_analyzer_agent."""
        lines: list[str] = []
        for _, intent in self.user_intent_specs():
            lines.append(f'     - `"{intent.id}"`: {intent.description}')
        return "\n".join(lines)

    def render_intent_ids_inline(self) -> str:
        """Render backticked intent IDs separated by commas."""
        return ", ".join(
            f"`{intent.id}`" for _, intent in self.user_intent_specs()
        )

    def render_orchestrator_routing_bullets(self) -> str:
        """Render target_agent routing rules for pegas_orchestrator."""
        lines: list[str] = []
        for agent in self.enabled_agents():
            if (
                not agent.orchestrator_sub_agent
                or agent.role == AgentRole.INTAKE
            ):
                continue
            if (
                agent.role == AgentRole.GATE
                and agent.gate_type == GateType.LANGUAGE
            ):
                lines.append(
                    f'    - `"{agent.name}"` -> call '
                    f'`transfer_to_agent(agent_name="{agent.name}")`.'
                )
            elif (
                agent.role == AgentRole.GATE
                and agent.gate_type == GateType.MFA
            ):
                lines.append(
                    f'    - `"{agent.name}"` -> if `{{auth_status?}}` is '
                    f'`"{AuthStatus.LOCKED_OUT}"`, inform the caller that '
                    "identity verification is locked and offer general "
                    "knowledge help; otherwise briefly inform the caller we "
                    "will verify their identity first and call "
                    f'`transfer_to_agent(agent_name="{agent.name}")`.'
                )
            elif agent.is_restricted:
                mfa_name = self.mfa_gate_agent_name()
                lines.append(
                    f'    - `"{agent.name}"` -> if `{{auth_status?}}` is '
                    f'`"{AuthStatus.VERIFIED}"`, call '
                    f'`transfer_to_agent(agent_name="{agent.name}")`; '
                    "otherwise call "
                    f'`transfer_to_agent(agent_name="{mfa_name}")`.'
                )
            else:
                lines.append(
                    f'    - `"{agent.name}"` -> briefly transition and call '
                    f'`transfer_to_agent(agent_name="{agent.name}")`.'
                )
        return "\n".join(lines)

    def render_planner_priority_rules(self) -> str:
        """Render priority ordering rules for task_planner_agent."""
        unrestricted = [
            f"`{intent.id}` (priority {intent.priority})"
            for _, intent in self.user_intent_specs()
            if intent.task_class == TaskClass.UNRESTRICTED
        ]
        restricted = [
            f"`{intent.id}` (priority {intent.priority})"
            for _, intent in self.user_intent_specs()
            if intent.task_class == TaskClass.RESTRICTED
        ]
        meta = self.task_metadata()
        mfa_prio = meta.get("mfa", (TaskClass.GATE, 20, "mfa_agent"))[1]
        lines = [
            "   - Unrestricted intents first: "
            + (", ".join(unrestricted) if unrestricted else "none")
            + ".",
            (
                f"   - Priority {mfa_prio} (MFA Gate): `mfa` automatically "
                "added before any restricted tasks when "
                f'`auth_status != "{AuthStatus.VERIFIED}"`.'
            ),
            "   - Restricted intents after `mfa`: "
            + (", ".join(restricted) if restricted else "none")
            + ".",
            (
                "   - If no concrete intents were stated (`intents=[]`), "
                "leaves the queue unchanged and returns "
                '`status="awaiting_intent"`.'
            ),
        ]
        return "\n".join(lines)


_ACTIVE_REGISTRY: AgentRegistry | None = None


def load_registry(path: Path | str = DEFAULT_REGISTRY_PATH) -> AgentRegistry:
    """Load and validate an AgentRegistry from a YAML file."""
    reg_path = Path(path)
    with reg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    return AgentRegistry.model_validate(raw)


def get_registry() -> AgentRegistry:
    """Return the active singleton AgentRegistry (loading registry.yaml once)."""
    global _ACTIVE_REGISTRY
    if _ACTIVE_REGISTRY is None:
        _ACTIVE_REGISTRY = load_registry(DEFAULT_REGISTRY_PATH)
    return _ACTIVE_REGISTRY


def set_registry(registry: AgentRegistry | None) -> None:
    """Override or reset the active singleton AgentRegistry (for testing)."""
    global _ACTIVE_REGISTRY
    _ACTIVE_REGISTRY = registry
