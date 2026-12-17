"""Standardized sub-agent builder helper for Pegas Bank specialist agents."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from google.adk.agents import Agent

from pegas_agent.config import get_generate_content_config
from pegas_agent.gates_callbacks import (
    make_after_model_guard,
    make_before_agent_guard,
    make_before_tool_guard,
)
from pegas_agent.tools import complete_current_task_tool


def build_specialist_agent(
    *,
    name: str,
    description: str,
    instruction: str,
    tools: Sequence[Any] | None = None,
    model: str = "",
    include_complete_task_tool: bool = True,
) -> Agent:
    """Construct a standardized Pegas Bank specialist sub-agent.

    Automatically attaches:
    - ``disallow_transfer_to_peers=True``
    - ``before_agent_callback`` and ``before_tool_callback`` guardrails
    - ``complete_current_task_tool`` (when ``include_complete_task_tool=True``)
    """
    agent_tools: list[Any] = list(tools) if tools else []
    if (
        include_complete_task_tool
        and complete_current_task_tool not in agent_tools
    ):
        agent_tools.append(complete_current_task_tool)

    return Agent(
        name=name,
        model=model,
        mode="chat",
        description=description,
        instruction=instruction,
        tools=agent_tools,
        disallow_transfer_to_peers=True,
        generate_content_config=get_generate_content_config(),
        before_agent_callback=make_before_agent_guard(name),
        before_tool_callback=make_before_tool_guard(name),
        after_model_callback=make_after_model_guard(name),
    )
