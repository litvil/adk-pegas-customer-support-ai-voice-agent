"""ADK entrypoint exposing ``root_agent`` for Pegas Bank customer support."""

from __future__ import annotations

from pegas_agent.agents import build_pegas_agent, pegas_orchestrator

root_agent = pegas_orchestrator

__all__ = ["build_pegas_agent", "pegas_orchestrator", "root_agent"]
