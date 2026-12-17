"""Dummy knowledge base and supported operations catalog for Pegas Bank."""

from __future__ import annotations

from pegas_agent.registry import get_registry


def get_supported_operations_catalog() -> str:
    """Render the supported Pegas Bank operations catalog from the registry."""
    return get_registry().render_supported_operations_catalog()


SUPPORTED_OPERATIONS_CATALOG = get_supported_operations_catalog()