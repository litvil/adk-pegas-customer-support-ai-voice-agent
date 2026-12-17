"""Tools owned by knowledge_agent."""

from __future__ import annotations

from typing import Any

from google.adk.tools.tool_context import ToolContext

from pegas_agent.enums import ToolStatus
from pegas_agent.knowledge.embeddings import TASK_QUERY, GeminiEmbedder
from pegas_agent.knowledge.store import QdrantKnowledgeStore

SEARCH_LIMIT = 4
UNAVAILABLE = "Knowledge search is unavailable."


def get_embedder() -> GeminiEmbedder:
    """Return the process embedder. Tests monkeypatch this."""
    return GeminiEmbedder()


def get_store() -> QdrantKnowledgeStore:
    """Return the process store. Tests monkeypatch this."""
    return QdrantKnowledgeStore()


def search_bank_knowledge_tool(
    query: str,
    tool_context: ToolContext,
) -> dict[str, Any]:
    """Search the public Pegas Bank knowledge collection."""
    del tool_context
    if query.strip() == "":
        return {
            "status": ToolStatus.ERROR,
            "message": "Query is empty.",
        }
    try:
        vector = get_embedder().embed([query], task_type=TASK_QUERY)[0]
        hits = get_store().search(vector, limit=SEARCH_LIMIT)
    except Exception:  # noqa: BLE001
        return {
            "status": ToolStatus.ERROR,
            "message": UNAVAILABLE,
        }
    return {
        "status": ToolStatus.OK,
        "matches": [
            {
                "source_path": hit.source_path,
                "title": hit.title,
                "heading": hit.heading,
                "text": hit.text,
                "score": hit.score,
            }
            for hit in hits
        ],
    }


__all__ = ["search_bank_knowledge_tool"]