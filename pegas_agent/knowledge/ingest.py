"""Manual ingest of the Pegas Markdown knowledge folder."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pegas_agent.knowledge.chunking import chunk_markdown
from pegas_agent.knowledge.embeddings import (
    TASK_DOCUMENT,
    GeminiEmbedder,
)
from pegas_agent.knowledge.store import (
    QdrantKnowledgeStore,
    StoreError,
)
from pegas_agent.knowledge.sync import (
    Delete,
    DiskFile,
    Insert,
    Skip,
    StoredFile,
    Update,
    content_hash,
    plan_sync,
)

DEFAULT_DOCS = Path(__file__).resolve().parent / "docs"


def load_disk(folder: Path) -> tuple[list[DiskFile], list[str]]:
    """Read top-level ``*.md`` files. Return files and empty names."""
    files: list[DiskFile] = []
    warnings: list[str] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.suffix != ".md":
            continue
        raw = path.read_bytes()
        if raw.strip() == b"":
            warnings.append(path.name)
            files.append(
                DiskFile(path.name, content_hash(raw), (), empty=True)
            )
            continue
        chunks = tuple(chunk_markdown(path.name, raw.decode("utf-8")))
        files.append(
            DiskFile(
                path.name,
                content_hash(raw),
                chunks,
                empty=False,
            )
        )
    return files, warnings


def run_ingest(folder: Path, *, store: object, embedder: object) -> str:
    """Sync ``folder`` into ``store``. Return the summary line."""
    store.prepare()
    disk, warnings = load_disk(folder)
    for name in warnings:
        print(
            f"warning: {name} is empty; removing its chunks",
            file=sys.stderr,
        )
    stored = [
        StoredFile(point.source_path, point.content_hash)
        for point in store.stored_points()
    ]
    unique: dict[str, str] = {}
    for item in stored:
        unique[item.source_path] = item.content_hash
    actions = plan_sync(
        disk,
        [StoredFile(path, digest) for path, digest in unique.items()],
    )
    inserted = updated = skipped = 0
    writes = [
        action
        for action in actions
        if isinstance(action, (Insert, Update))
    ]
    for action in actions:
        if isinstance(action, Skip):
            skipped += 1
    for action in writes:
        texts = [chunk.text for chunk in action.chunks]
        vectors = embedder.embed(texts, task_type=TASK_DOCUMENT)
        digest = next(
            item.content_hash
            for item in disk
            if item.source_path == action.source_path
        )
        store.delete_path(action.source_path)
        store.upsert_path(
            action.source_path,
            digest,
            action.chunks,
            vectors,
        )
        if isinstance(action, Insert):
            inserted += 1
        else:
            updated += 1
    deleted = 0
    for action in actions:
        if isinstance(action, Delete):
            store.delete_path(action.source_path)
            deleted += 1
    return (
        f"inserted={inserted} updated={updated} "
        f"skipped={skipped} deleted={deleted}"
    )


def main(argv: list[str] | None = None) -> None:
    """Ingest the default docs folder, or the folder in ``argv[0]``."""
    if not os.environ.get("GOOGLE_API_KEY"):
        print("GOOGLE_API_KEY is not set", file=sys.stderr)
        raise SystemExit(1)
    args = list(sys.argv[1:] if argv is None else argv)
    folder = Path(args[0]) if args else DEFAULT_DOCS
    try:
        line = run_ingest(
            folder,
            store=QdrantKnowledgeStore(),
            embedder=GeminiEmbedder(),
        )
    except StoreError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
    except Exception as exc:
        print(f"embedding failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(line)


if __name__ == "__main__":
    main()