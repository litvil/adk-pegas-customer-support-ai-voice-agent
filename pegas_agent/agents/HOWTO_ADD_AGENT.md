# How to Add a New Agent & Intents

Adding a new specialist sub-agent and one or more intents it serves requires **two steps**:

## Step 1: Create the Specialist Agent Builder

Create `pegas_agent/agents/<your_agent>/` with `enums.py` (for agent-specific state/phase `StrEnum` types), `<your_agent>_tools.py` (for agent-specific tools), `system_instructions.py`, `<your_agent>.py`, and `__init__.py` using `build_specialist_agent`:

```python
from __future__ import annotations

from google.adk.agents import Agent

from pegas_agent.agents.base import build_specialist_agent
from pegas_agent.agents.cards_agent.cards_agent_tools import replace_card_tool
from pegas_agent.agents.cards_agent.system_instructions import CARDS_INSTRUCTION


def build_cards_agent(model: str = "") -> Agent:
    """Construct a fresh cards_agent instance."""
    return build_specialist_agent(
        name="cards_agent",
        model=model,
        description="Restricted specialist for locking or replacing cards.",
        instruction=CARDS_INSTRUCTION,
        tools=[replace_card_tool],
    )


cards_agent = build_cards_agent()
```

`build_specialist_agent()` automatically wires:
- `disallow_transfer_to_peers=True`
- `before_agent_callback` and `before_tool_callback` guardrails
- `complete_current_task_tool` (unless `include_complete_task_tool=False`)

## Step 2: Register the Agent and Its Intents in `pegas_agent/registry.yaml`

Add an entry under `agents:` in `pegas_agent/registry.yaml`:

```yaml
  - name: cards_agent
    role: specialist
    builder: pegas_agent.agents.cards_agent:build_cards_agent
    orchestrator_sub_agent: true
    enabled: true
    initial_state:
      card_replacement_draft: null
    intents:
      - id: card_benefits_faq
        title: Credit Card Benefits FAQ
        task_class: unrestricted
        priority: 11
        user_intent: true
        description: >-
          questions about credit card travel insurance or lounge benefits.
      - id: replace_damaged_card
        title: Replace Damaged or Lost Card
        task_class: restricted
        priority: 32
        user_intent: true
        description: >-
          requests to lock or replace a damaged, lost, or stolen card.
```

### Priority & Access Rules
- **Unrestricted intents** (`task_class: unrestricted`): Must have `0 < priority < 20` (executed before MFA).
- **MFA Gate** (`mfa`): Fixed at `priority: 20`. Automatically injected when any `restricted` intent is queued and `auth_status != "VERIFIED"`.
- **Restricted intents** (`task_class: restricted`): Must have `priority > 20` (executed after MFA verification).
- **One-to-many intents**: A single agent can list multiple intents in `intents:`. If any intent on the agent is `restricted`, the agent requires `auth_status == "VERIFIED"`.
- **Automatic propagation**: Schemas (`IntentItem`, `Task`), gates (`allowed_agents`, `INITIAL_SESSION_STATE`), task queue planning (`plan_tasks`, `build_task_queue_tool`), orchestrator `sub_agents`, and system instructions for `pegas_orchestrator`, `intent_analyzer_agent`, and `task_planner_agent` all update automatically from `registry.yaml`.
