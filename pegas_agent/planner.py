"""Priority task queue planner for Pegas Bank multi-intent utterances."""

from __future__ import annotations

import copy
from collections.abc import Mapping, MutableMapping
from typing import Any

from pegas_agent.enums import AuthStatus, TaskClass, TaskStatus
from pegas_agent.gates import (
    AGENT_LANGUAGE,
    has_valid_language,
)
from pegas_agent.registry import get_registry
from pegas_agent.schemas import (
    IntentAnalysis,
    IntentId,
    Task,
    TaskQueue,
    TaskType,
)

TASK_METADATA: dict[TaskType, tuple[TaskClass, int, str]] = (
    get_registry().task_metadata()
)

UNRESTRICTED_INTENTS: frozenset[IntentId] = (
    get_registry().unrestricted_intent_ids()
)
RESTRICTED_INTENTS: frozenset[IntentId] = (
    get_registry().restricted_intent_ids()
)


def _coerce_analysis(
    analysis: IntentAnalysis | Mapping[str, Any] | list[str],
    notes: str | None = None,
) -> IntentAnalysis:
    """Coerce an IntentAnalysis, dict, or list of intent names."""
    if isinstance(analysis, IntentAnalysis):
        return analysis
    if isinstance(analysis, list):
        items = [
            {"intent": item, "notes": notes}
            for item in analysis
            if isinstance(item, str) and item.strip()
        ]
        return IntentAnalysis.model_validate({"intents": items})
    if isinstance(analysis, Mapping):
        return IntentAnalysis.model_validate(dict(analysis))
    raise TypeError(f"Unsupported analysis type: {type(analysis).__name__}")


def _load_existing_tasks(state: Mapping[str, Any]) -> list[Task]:
    """Load existing Task objects from state['task_queue']."""
    raw_queue = state.get("task_queue") or []
    tasks: list[Task] = []
    for item in raw_queue:
        if isinstance(item, Task):
            tasks.append(item.model_copy(deep=True))
        elif isinstance(item, Mapping):
            tasks.append(Task.model_validate(dict(item)))
    return tasks


def _sync_state_from_tasks(
    tasks: list[Task],
    state: MutableMapping[str, Any] | None = None,
) -> TaskQueue:
    """Activate the first incomplete task and sync state['task_queue']."""
    active_assigned = False
    current_task_dict: dict[str, Any] | None = None

    for task in tasks:
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            continue
        if not active_assigned:
            task.status = TaskStatus.IN_PROGRESS
            current_task_dict = task.model_dump(mode="json")
            active_assigned = True
        else:
            task.status = TaskStatus.PENDING

    queue = TaskQueue(tasks=tasks)
    if state is not None and hasattr(state, "__setitem__"):
        state["task_queue"] = [t.model_dump(mode="json") for t in queue.tasks]
        state["current_task"] = current_task_dict
        state["active_workflow"] = (
            current_task_dict["target_agent"]
            if current_task_dict is not None
            else "idle"
        )
    return queue


def plan_tasks(
    analysis: IntentAnalysis | Mapping[str, Any] | list[str],
    state: Mapping[str, Any],
    *,
    notes: str | None = None,
) -> TaskQueue:
    """Build or update the prioritized task queue from extracted intents.

    Ordering rules:
    1. If language is not set in state, the mandatory priority-0 'language'
       task stays at the head of the queue.
    2. Unrestricted tasks ('general_knowledge', priority 10) come first.
    3. If any restricted task ('profile_information', 'book_appointment') is
       present and state['auth_status'] != 'VERIFIED', an 'mfa' gate task
       (priority 20) is automatically injected before the restricted tasks.
    4. Restricted tasks ('profile_information' priority 30, 'book_appointment'
       priority 31) come after 'mfa'.
    5. When analysis.intents is empty (e.g. 'let me think', 'emm..', 'can you
       repeat'), no new tasks or MFA gate are added.
    """
    parsed = _coerce_analysis(analysis, notes=notes)
    existing = _load_existing_tasks(state)

    completed_or_failed = [
        t
        for t in existing
        if t.status in (TaskStatus.COMPLETED, TaskStatus.FAILED)
    ]
    incomplete = [
        t
        for t in existing
        if t.status in (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)
    ]

    # If language is already set in state, mark any leftover language task done.
    if has_valid_language(state):
        still_incomplete: list[Task] = []
        for task in incomplete:
            if task.type == "language":
                task.status = TaskStatus.COMPLETED
                completed_or_failed.append(task)
            else:
                still_incomplete.append(task)
        incomplete = still_incomplete
    elif not any(t.type == "language" for t in incomplete):
        incomplete.insert(
            0,
            Task(
                id="task_lang",
                type="language",
                task_class=TaskClass.GATE,
                target_agent=AGENT_LANGUAGE,
                status=TaskStatus.IN_PROGRESS,
                priority=0,
                notes="Mandatory language selection (en, fr-CA, ru)",
            ),
        )

    # If intents list is empty (hesitation / repeat / clarification), keep
    # existing queue untouched without injecting fake tasks or MFA.
    if not parsed.intents:
        all_tasks = completed_or_failed + incomplete
        return _sync_state_from_tasks(all_tasks, state)

    # Deduplicate intents while preserving order and combining notes.
    deduped_notes: dict[IntentId, str | None] = {}
    ordered_intents: list[IntentId] = []
    for item in parsed.intents:
        if item.intent not in deduped_notes:
            ordered_intents.append(item.intent)
            deduped_notes[item.intent] = item.notes
        elif item.notes and not deduped_notes[item.intent]:
            deduped_notes[item.intent] = item.notes

    reg = get_registry()
    task_metadata = reg.task_metadata()
    restricted_intents = reg.restricted_intent_ids()

    by_type: dict[TaskType, Task] = {t.type: t for t in incomplete}
    next_idx = len(completed_or_failed) + len(incomplete) + 1

    for intent_id in ordered_intents:
        task_type: TaskType = intent_id
        intent_note = deduped_notes[intent_id]
        if task_type in by_type:
            if intent_note:
                by_type[task_type].notes = intent_note
            continue
        task_class, priority, target_agent = task_metadata[task_type]
        by_type[task_type] = Task(
            id=f"task_{next_idx}_{task_type}",
            type=task_type,
            task_class=task_class,
            target_agent=target_agent,
            status=TaskStatus.PENDING,
            priority=priority,
            notes=intent_note,
        )
        next_idx += 1

    has_restricted = any(
        t.type in restricted_intents or t.task_class == TaskClass.RESTRICTED
        for t in by_type.values()
    )
    auth_status = state.get("auth_status", AuthStatus.UNVERIFIED)

    if has_restricted and auth_status != AuthStatus.VERIFIED:
        if "mfa" not in by_type:
            task_class, priority, target_agent = task_metadata["mfa"]
            by_type["mfa"] = Task(
                id=f"task_{next_idx}_mfa",
                type="mfa",
                task_class=task_class,
                target_agent=target_agent,
                status=TaskStatus.PENDING,
                priority=priority,
                notes="Auto-injected 2-step MFA before restricted tasks",
            )
    elif auth_status == AuthStatus.VERIFIED and "mfa" in by_type:
        mfa_task = by_type.pop("mfa")
        mfa_task.status = TaskStatus.COMPLETED
        completed_or_failed.append(mfa_task)

    sorted_incomplete = sorted(
        by_type.values(),
        key=lambda t: t.priority,
    )
    all_tasks = completed_or_failed + sorted_incomplete
    return _sync_state_from_tasks(all_tasks, state)


def complete_active_task(
    state: MutableMapping[str, Any],
    *,
    task_type: TaskType | None = None,
    summary: str | None = None,
) -> dict[str, Any] | None:
    """Mark the active (or matching task_type) task COMPLETED and advance."""
    tasks = _load_existing_tasks(state)
    completed_any = False

    for task in tasks:
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            continue
        if task_type is None and task.status == TaskStatus.IN_PROGRESS:
            task.status = TaskStatus.COMPLETED
            if summary:
                task.notes = summary
            completed_any = True
            break
        if task_type is not None and task.type == task_type:
            task.status = TaskStatus.COMPLETED
            if summary:
                task.notes = summary
            completed_any = True
            break

    if not completed_any and task_type is None:
        for task in tasks:
            if task.status == TaskStatus.PENDING:
                task.status = TaskStatus.COMPLETED
                if summary:
                    task.notes = summary
                break

    _sync_state_from_tasks(tasks, state)
    current = state.get("current_task")
    return copy.deepcopy(current) if isinstance(current, dict) else None


def fail_active_task(
    state: MutableMapping[str, Any],
    *,
    task_type: TaskType | None = None,
    reason: str | None = None,
) -> dict[str, Any] | None:
    """Mark the active (or matching task_type) task FAILED."""
    tasks = _load_existing_tasks(state)
    for task in tasks:
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            continue
        if task_type is None or task.type == task_type:
            task.status = TaskStatus.FAILED
            if reason:
                task.notes = reason
            break
    _sync_state_from_tasks(tasks, state)
    current = state.get("current_task")
    return copy.deepcopy(current) if isinstance(current, dict) else None
