"""Gemini embeddings shared by ingest and search."""

from __future__ import annotations

import os
from typing import Any

from google.genai import types

EMBEDDING_DIM = 768
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
TASK_DOCUMENT = "RETRIEVAL_DOCUMENT"
TASK_QUERY = "RETRIEVAL_QUERY"


def get_embedding_model() -> str:
    """Return the configured Gemini embedding model name."""
    return os.environ.get("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)


class GeminiEmbedder:
    """Call ``embed_content`` with the shared size and task type."""

    def __init__(
        self,
        client: Any | None = None,
        model: str | None = None,
    ) -> None:
        self._client = client
        self._model = model or get_embedding_model()

    def embed(
        self,
        texts: list[str],
        *,
        task_type: str,
    ) -> list[list[float]]:
        """Embed ``texts``. Each vector has ``EMBEDDING_DIM`` values."""
        client = self._client
        if client is None:
            from google import genai

            client = genai.Client()
            self._client = client
        response = client.models.embed_content(
            model=self._model,
            contents=texts,
            config=types.EmbedContentConfig(
                output_dimensionality=EMBEDDING_DIM,
                task_type=task_type,
            ),
        )
        return [list(item.values) for item in response.embeddings]