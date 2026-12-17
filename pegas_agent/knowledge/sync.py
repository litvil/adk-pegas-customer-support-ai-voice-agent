"""Decide which corpus files to insert, update, skip, or delete."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from pegas_agent.knowledge.chunking import Chunk


def content_hash(raw: bytes) -> str:
    """Return the hex SHA-256 of the raw file bytes."""
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class DiskFile:
    """One Markdown file read from the corpus folder."""

    source_path: str
    content_hash: str
    chunks: tuple[Chunk, ...]
    empty: bool = False


@dataclass(frozen=True)
class StoredFile:
    """A path already present in Qdrant, with its stored file hash."""

    source_path: str
    content_hash: str


@dataclass(frozen=True)
class Skip:
    """Stored hash matches the file on disk."""

    source_path: str
    kind: str = "skip"


@dataclass(frozen=True)
class Insert:
    """Path is not in Qdrant yet."""

    source_path: str
    chunks: tuple[Chunk, ...]
    kind: str = "insert"


@dataclass(frozen=True)
class Update:
    """Stored hash differs from the file on disk."""

    source_path: str
    chunks: tuple[Chunk, ...]
    kind: str = "update"


@dataclass(frozen=True)
class Delete:
    """Stored path has no non-empty file on disk."""

    source_path: str
    kind: str = "delete"


Action = Skip | Insert | Update | Delete


def plan_sync(
    disk: list[DiskFile],
    stored: list[StoredFile],
) -> list[Action]:
    """Return sync actions sorted by ``source_path``."""
    stored_by = {item.source_path: item for item in stored}
    actions: list[Action] = []
    seen: set[str] = set()
    for item in disk:
        seen.add(item.source_path)
        if item.empty:
            if item.source_path in stored_by:
                actions.append(Delete(item.source_path))
            continue
        previous = stored_by.get(item.source_path)
        if previous is None:
            actions.append(Insert(item.source_path, item.chunks))
        elif previous.content_hash == item.content_hash:
            actions.append(Skip(item.source_path))
        else:
            actions.append(Update(item.source_path, item.chunks))
    for source_path in stored_by:
        if source_path not in seen:
            actions.append(Delete(source_path))
    actions.sort(key=lambda action: action.source_path)
    return actions