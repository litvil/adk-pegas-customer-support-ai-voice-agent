"""Qdrant collection for the Pegas public knowledge base."""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from pegas_agent.knowledge.chunking import Chunk
from pegas_agent.knowledge.embeddings import EMBEDDING_DIM, get_embedding_model

DEFAULT_QDRANT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "pegas_bank_knowledge"
QDRANT_TIMEOUT = 5
UNAVAILABLE = "Knowledge search is unavailable."


class StoreError(Exception):
    """Qdrant is unreachable, missing, or configured differently."""


@dataclass(frozen=True)
class SearchHit:
    """One retrieved chunk."""

    source_path: str
    title: str
    heading: str
    text: str
    score: float


@dataclass(frozen=True)
class StoredPoint:
    """Identity fields scrolled back from an existing point."""

    source_path: str
    content_hash: str
    embedding_model: str


def get_qdrant_url() -> str:
    """Return the configured Qdrant REST URL."""
    return os.environ.get("QDRANT_URL", DEFAULT_QDRANT_URL)


def get_collection_name() -> str:
    """Return the configured collection name."""
    return os.environ.get("QDRANT_COLLECTION", DEFAULT_COLLECTION)


def point_id(source_path: str, chunk_index: int) -> str:
    """Return the stable UUID5 for one chunk."""
    name = (
        f"https://pegas.bank/knowledge/{source_path}#{chunk_index}"
    )
    return str(uuid.uuid5(uuid.NAMESPACE_URL, name))


class QdrantKnowledgeStore:
    """Read and write the knowledge collection."""

    def __init__(
        self,
        client: Any | None = None,
        collection: str | None = None,
    ) -> None:
        self._client = client
        self._collection = collection or get_collection_name()

    def _client_or_open(self) -> Any:
        if self._client is None:
            self._client = QdrantClient(
                url=get_qdrant_url(),
                timeout=QDRANT_TIMEOUT,
            )
        return self._client

    def prepare(self) -> None:
        """Create the collection or reject an incompatible one."""
        client = self._client_or_open()
        try:
            exists = client.collection_exists(self._collection)
        except Exception as exc:
            raise StoreError(UNAVAILABLE) from exc
        if not exists:
            client.create_collection(
                collection_name=self._collection,
                vectors_config=VectorParams(
                    size=EMBEDDING_DIM,
                    distance=Distance.COSINE,
                ),
            )
            client.create_payload_index(
                collection_name=self._collection,
                field_name="source_path",
                field_schema=PayloadSchemaType.KEYWORD,
            )
            return
        self._require_compatible(client)

    def stored_points(self) -> list[StoredPoint]:
        """Scroll payload identity fields. Vectors are omitted."""
        client = self._client_or_open()
        records = self._scroll(client)
        points: list[StoredPoint] = []
        for record in records:
            payload = record.payload or {}
            points.append(
                StoredPoint(
                    source_path=str(payload.get("source_path", "")),
                    content_hash=str(payload.get("content_hash", "")),
                    embedding_model=str(payload.get("embedding_model", "")),
                )
            )
        return points

    def delete_path(self, source_path: str) -> None:
        """Delete every point whose ``source_path`` matches."""
        client = self._client_or_open()
        client.delete(
            collection_name=self._collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="source_path",
                        match=MatchValue(value=source_path),
                    )
                ]
            ),
        )

    def upsert_path(
        self,
        source_path: str,
        content_hash: str,
        chunks: tuple[Chunk, ...],
        vectors: list[list[float]],
    ) -> None:
        """Write one point per chunk. Ids come from ``point_id``."""
        model = get_embedding_model()
        points = []
        for chunk, vector in zip(chunks, vectors, strict=True):
            points.append(
                PointStruct(
                    id=point_id(source_path, chunk.chunk_index),
                    vector=vector,
                    payload={
                        "source_path": source_path,
                        "content_hash": content_hash,
                        "chunk_index": chunk.chunk_index,
                        "title": chunk.title,
                        "heading": chunk.heading,
                        "text": chunk.text,
                        "embedding_model": model,
                    },
                )
            )
        self._client_or_open().upsert(
            collection_name=self._collection,
            points=points,
            wait=True,
        )

    def search(
        self,
        vector: list[float],
        *,
        limit: int = 4,
    ) -> list[SearchHit]:
        """Return the nearest chunks. Does not create the collection."""
        client = self._client_or_open()
        try:
            exists = client.collection_exists(self._collection)
        except Exception as exc:
            raise StoreError(UNAVAILABLE) from exc
        if not exists:
            raise StoreError(UNAVAILABLE)
        self._require_compatible(client)
        try:
            result = client.query_points(
                collection_name=self._collection,
                query=vector,
                limit=limit,
            )
        except Exception as exc:
            raise StoreError(UNAVAILABLE) from exc
        hits: list[SearchHit] = []
        for point in result.points:
            payload = point.payload or {}
            hits.append(
                SearchHit(
                    source_path=str(payload.get("source_path", "")),
                    title=str(payload.get("title", "")),
                    heading=str(payload.get("heading", "")),
                    text=str(payload.get("text", "")),
                    score=float(point.score),
                )
            )
        return hits

    def _require_compatible(self, client: Any) -> None:
        info = client.get_collection(self._collection)
        size = info.config.params.vectors.size
        if size != EMBEDDING_DIM:
            raise StoreError(
                f"Collection vector size is {size}, expected {EMBEDDING_DIM}."
            )
        expected = get_embedding_model()
        for record in self._scroll(client):
            payload = record.payload or {}
            found = payload.get("embedding_model")
            if found and found != expected:
                raise StoreError(
                    "Stored embedding model "
                    f"{found} does not match {expected}."
                )

    def _scroll(self, client: Any) -> list[Any]:
        all_records: list[Any] = []
        offset = None
        while True:
            records, next_offset = client.scroll(
                collection_name=self._collection,
                with_payload=True,
                with_vectors=False,
                limit=256,
                offset=offset,
            )
            all_records.extend(records)
            if next_offset is None:
                break
            offset = next_offset
        return all_records