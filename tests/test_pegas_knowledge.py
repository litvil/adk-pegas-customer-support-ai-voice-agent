import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from pegas_agent.agents.knowledge_agent.knowledge_agent import (
    build_knowledge_agent,
)
from pegas_agent.agents.knowledge_agent.knowledge_agent_tools import (
    search_bank_knowledge_tool,
)
from pegas_agent.registry import load_registry

knowledge_tools = sys.modules[search_bank_knowledge_tool.__module__]
from pegas_agent.enums import ToolStatus
from pegas_agent.knowledge.chunking import Chunk, chunk_markdown
from pegas_agent.knowledge.embeddings import (
    EMBEDDING_DIM,
    TASK_DOCUMENT,
    GeminiEmbedder,
    get_embedding_model,
)
from pegas_agent.knowledge.ingest import load_disk, main, run_ingest
from pegas_agent.knowledge.store import (
    QdrantKnowledgeStore,
    SearchHit,
    StoredPoint,
    StoreError,
    point_id,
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
from pegas_agent.knowledge.sync import (
    StoredFile as SyncStored,
)

DOCS = Path("pegas_agent/knowledge/docs")
DOC_NAMES = [
    "about-pegas-bank.md",
    "branches-and-hours.md",
    "cashback-visa.md",
    "etransfer-and-atm-limits.md",
    "everyday-chequing.md",
    "gics-and-registered-plans.md",
    "high-interest-savings.md",
    "horizon-world-elite.md",
    "mortgages.md",
    "personal-line-of-credit.md",
]


def test_heading_sections_include_title_and_heading():
    raw = (
        "# Mortgages\n\n"
        "Intro line\n\n"
        "## Fixed\n\n"
        "4.49% APR\n\n"
        "### Fine print\n\n"
        "still here\n"
    )
    chunks = chunk_markdown("mortgages.md", raw)
    assert len(chunks) == 2
    assert chunks[0].chunk_index == 0
    assert chunks[0].title == "Mortgages"
    assert chunks[0].heading == "Mortgages"
    assert chunks[0].text.startswith("Mortgages\n")
    assert "Intro line" in chunks[0].text
    assert chunks[1].chunk_index == 1
    assert chunks[1].heading == "Fixed"
    assert chunks[1].text.startswith("Mortgages\n")
    assert "\nFixed\n" in chunks[1].text
    assert "4.49% APR" in chunks[1].text
    assert "still here" in chunks[1].text


def test_title_only_file_is_one_chunk():
    chunks = chunk_markdown("about.md", "# About\n")
    assert len(chunks) == 1
    assert chunks[0].title == "About"
    assert chunks[0].heading == "About"


def test_empty_string_produces_no_chunks():
    assert chunk_markdown("empty.md", "") == []
    assert chunk_markdown("blank.md", "\n\n") == []


def test_missing_h1_uses_filename_stem():
    chunks = chunk_markdown("atm-limits.md", "Daily limit is $10,000.\n")
    assert chunks[0].title == "atm limits"
    assert "Daily limit is $10,000." in chunks[0].text


def _chunk(index: int = 0) -> Chunk:
    return Chunk(index, "Title", "Title", "Title\n\nTitle\n\nbody")


def test_content_hash_is_sha256_hex():
    digest = content_hash(b"abc")
    assert digest == (
        "ba7816bf8f01cfea414140de5dae2223"
        "b00361a396177a9cb410ff61f20015ad"
    )


def test_plan_sync_insert_skip_update_delete_sorted():
    same = _chunk()
    changed = _chunk()
    disk = [
        DiskFile("zeta.md", "new", (same,), False),
        DiskFile("same.md", "aaa", (same,), False),
        DiskFile("changed.md", "bbb", (changed,), False),
        DiskFile("gone-empty.md", "ignored", (), True),
    ]
    stored = [
        StoredFile("same.md", "aaa"),
        StoredFile("changed.md", "old"),
        StoredFile("gone-empty.md", "old"),
        StoredFile("missing.md", "old"),
    ]
    actions = plan_sync(disk, stored)
    assert [action.source_path for action in actions] == [
        "changed.md",
        "gone-empty.md",
        "missing.md",
        "same.md",
        "zeta.md",
    ]
    kinds = {action.source_path: action.kind for action in actions}
    assert kinds == {
        "changed.md": "update",
        "gone-empty.md": "delete",
        "missing.md": "delete",
        "same.md": "skip",
        "zeta.md": "insert",
    }
    update = next(action for action in actions if isinstance(action, Update))
    assert update.chunks == (changed,)
    insert = next(action for action in actions if isinstance(action, Insert))
    assert insert.chunks == (same,)
    assert any(isinstance(action, Skip) for action in actions)
    assert sum(isinstance(action, Delete) for action in actions) == 2


def test_plan_sync_empty_folder_deletes_every_stored_path():
    stored = [StoredFile("b.md", "1"), StoredFile("a.md", "2")]
    actions = plan_sync([], stored)
    assert [action.source_path for action in actions] == ["a.md", "b.md"]
    assert all(isinstance(action, Delete) for action in actions)


def test_unstored_empty_file_plans_no_action():
    disk = [DiskFile("new-empty.md", "x", (), True)]
    assert plan_sync(disk, []) == []


class _FakeModels:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def embed_content(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.1, 0.2])],
        )


class _FakeGenai:
    def __init__(self) -> None:
        self.models = _FakeModels()


def test_get_embedding_model_defaults_and_overrides(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    assert get_embedding_model() == "gemini-embedding-001"
    monkeypatch.setenv("EMBEDDING_MODEL", "other-model")
    assert get_embedding_model() == "other-model"


def test_gemini_embedder_sets_dim_and_task_type():
    client = _FakeGenai()
    embedder = GeminiEmbedder(client=client, model="gemini-embedding-001")
    vectors = embedder.embed(["rate"], task_type=TASK_DOCUMENT)
    assert vectors == [[0.1, 0.2]]
    call = client.models.calls[0]
    assert call["model"] == "gemini-embedding-001"
    assert call["contents"] == ["rate"]
    assert call["config"].output_dimensionality == EMBEDDING_DIM
    assert call["config"].task_type == TASK_DOCUMENT


def test_point_id_is_stable_uuid5():
    expected = str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            "https://pegas.bank/knowledge/mortgages.md#1",
        )
    )
    assert point_id("mortgages.md", 1) == expected


class _FakeQdrant:
    def __init__(
        self,
        *,
        exists: bool = False,
        size: int = 768,
        points: list | None = None,
        fail: bool = False,
    ) -> None:
        self.exists = exists
        self.size = size
        self.points = list(points or [])
        self.fail = fail
        self.created = None
        self.deleted = None
        self.upserted = None
        self.queries = []

    def collection_exists(self, collection_name: str) -> bool:
        if self.fail:
            raise TimeoutError("down")
        return self.exists

    def create_collection(self, **kwargs) -> None:
        self.created = kwargs
        self.exists = True
        self.size = kwargs["vectors_config"].size

    def create_payload_index(self, **kwargs) -> None:
        self.indexed = kwargs["field_name"]

    def get_collection(self, collection_name: str):
        vectors = SimpleNamespace(size=self.size)
        params = SimpleNamespace(vectors=vectors)
        config = SimpleNamespace(params=params)
        return SimpleNamespace(config=config)

    def scroll(self, **kwargs):
        return self.points, None

    def delete(self, **kwargs) -> None:
        self.deleted = kwargs

    def upsert(self, **kwargs) -> None:
        self.upserted = kwargs

    def query_points(self, **kwargs):
        self.queries.append(kwargs)
        hit = SimpleNamespace(
            score=0.82,
            payload={
                "source_path": "mortgages.md",
                "title": "Mortgages",
                "heading": "Fixed",
                "text": "4.49%",
            },
        )
        return SimpleNamespace(points=[hit])


def test_prepare_creates_collection_and_payload_index():
    client = _FakeQdrant(exists=False)
    store = QdrantKnowledgeStore(client=client, collection="pegas_bank_knowledge")
    store.prepare()
    assert client.created["collection_name"] == "pegas_bank_knowledge"
    assert client.created["vectors_config"].size == 768
    assert client.indexed == "source_path"


def test_prepare_rejects_wrong_vector_size():
    client = _FakeQdrant(exists=True, size=4)
    store = QdrantKnowledgeStore(client=client, collection="kb")
    with pytest.raises(StoreError, match="768"):
        store.prepare()


def test_prepare_rejects_different_embedding_model(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    point = SimpleNamespace(
        payload={
            "source_path": "a.md",
            "content_hash": "abc",
            "embedding_model": "other-model",
        }
    )
    client = _FakeQdrant(exists=True, points=[point])
    store = QdrantKnowledgeStore(client=client, collection="kb")
    with pytest.raises(StoreError, match="embedding model"):
        store.prepare()


class _PagingFakeQdrant:
    PAGE2_CURSOR = "page-2"

    def __init__(self) -> None:
        self.scroll_calls: list[dict] = []
        self.page1 = [
            SimpleNamespace(
                payload={
                    "source_path": "a.md",
                    "content_hash": "hash-a",
                    "embedding_model": "gemini-embedding-001",
                }
            )
        ]
        self.page2 = [
            SimpleNamespace(
                payload={
                    "source_path": "b.md",
                    "content_hash": "hash-b",
                    "embedding_model": "gemini-embedding-001",
                }
            )
        ]

    def scroll(self, **kwargs):
        self.scroll_calls.append(kwargs)
        offset = kwargs.get("offset")
        if offset is None:
            return self.page1, self.PAGE2_CURSOR
        if offset == self.PAGE2_CURSOR:
            return self.page2, None
        raise AssertionError(f"unexpected scroll offset: {offset!r}")


def test_stored_points_scrolls_every_page():
    client = _PagingFakeQdrant()
    store = QdrantKnowledgeStore(client=client, collection="kb")
    points = store.stored_points()
    assert points == [
        StoredPoint("a.md", "hash-a", "gemini-embedding-001"),
        StoredPoint("b.md", "hash-b", "gemini-embedding-001"),
    ]
    assert len(client.scroll_calls) == 2
    assert client.scroll_calls[0]["offset"] is None
    assert client.scroll_calls[0]["limit"] == 256
    assert client.scroll_calls[1]["offset"] == _PagingFakeQdrant.PAGE2_CURSOR


def test_prepare_wraps_connection_failure():
    client = _FakeQdrant(fail=True)
    store = QdrantKnowledgeStore(client=client, collection="kb")
    with pytest.raises(StoreError, match="unavailable"):
        store.prepare()


def test_upsert_delete_and_search_use_path_and_payload(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    client = _FakeQdrant(exists=True)
    store = QdrantKnowledgeStore(client=client, collection="kb")
    chunk = Chunk(0, "Mortgages", "Fixed", "Mortgages\n\nFixed\n\n4.49%")
    store.upsert_path("mortgages.md", "hash1", (chunk,), [[0.1, 0.2]])
    point = client.upserted["points"][0]
    assert point.id == point_id("mortgages.md", 0)
    assert point.payload["content_hash"] == "hash1"
    assert point.payload["embedding_model"] == "gemini-embedding-001"
    store.delete_path("mortgages.md")
    assert client.deleted["points_selector"] is not None
    hits = store.search([0.1, 0.2], limit=4)
    assert hits[0].source_path == "mortgages.md"
    assert hits[0].score == 0.82
    assert client.queries[0]["limit"] == 4


class _FakeEmbedder:
    def __init__(self, fail_on: str | None = None) -> None:
        self.fail_on = fail_on
        self.texts: list[str] = []

    def embed(self, texts: list[str], *, task_type: str) -> list[list[float]]:
        assert task_type == TASK_DOCUMENT
        self.texts.extend(texts)
        if self.fail_on and any(self.fail_on in text for text in texts):
            raise RuntimeError("embed failed")
        return [[0.1, 0.2] for _ in texts]


class _MemoryStore:
    def __init__(self, stored: list[SyncStored] | None = None) -> None:
        self.files = {item.source_path: item.content_hash for item in (stored or [])}
        self.deleted: list[str] = []
        self.upserts: list[str] = []
        self.prepared = False

    def prepare(self) -> None:
        self.prepared = True

    def stored_points(self):
        from pegas_agent.knowledge.store import StoredPoint

        return [
            StoredPoint(path, digest, "gemini-embedding-001")
            for path, digest in self.files.items()
        ]

    def delete_path(self, source_path: str) -> None:
        self.deleted.append(source_path)
        self.files.pop(source_path, None)

    def upsert_path(self, source_path, content_hash, chunks, vectors) -> None:
        self.upserts.append(source_path)
        self.files[source_path] = content_hash


def test_load_disk_reads_only_top_level_markdown(tmp_path: Path):
    (tmp_path / "a.md").write_text("# A\n\n## One\n\nfact\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignore", encoding="utf-8")
    (tmp_path / "empty.md").write_bytes(b"")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "hidden.md").write_text("# Hidden\n", encoding="utf-8")
    disk, warnings = load_disk(tmp_path)
    names = sorted(item.source_path for item in disk)
    assert names == ["a.md", "empty.md"]
    assert warnings == ["empty.md"]
    filled = next(item for item in disk if item.source_path == "a.md")
    assert filled.empty is False
    assert filled.chunks[0].title == "A"
    empty = next(item for item in disk if item.source_path == "empty.md")
    assert empty.empty is True
    assert empty.chunks == ()


def test_run_ingest_summary_and_embed_before_delete(tmp_path: Path, capsys):
    (tmp_path / "keep.md").write_text("# Keep\n\nsame\n", encoding="utf-8")
    (tmp_path / "edit.md").write_text("# Edit\n\nnew\n", encoding="utf-8")
    (tmp_path / "fresh.md").write_text("# Fresh\n\nnew file\n", encoding="utf-8")
    (tmp_path / "blank.md").write_bytes(b"")
    keep_hash = content_hash((tmp_path / "keep.md").read_bytes())
    store = _MemoryStore(
        [
            SyncStored("keep.md", keep_hash),
            SyncStored("edit.md", "old-hash"),
            SyncStored("blank.md", "old-hash"),
            SyncStored("removed.md", "old-hash"),
        ]
    )
    embedder = _FakeEmbedder()
    line = run_ingest(tmp_path, store=store, embedder=embedder)
    assert line == "inserted=1 updated=1 skipped=1 deleted=2"
    assert store.prepared is True
    assert store.upserts == ["edit.md", "fresh.md"]
    assert store.deleted == ["edit.md", "fresh.md", "blank.md", "removed.md"]
    warning = capsys.readouterr().err
    assert "blank.md is empty" in warning


def test_embedding_failure_keeps_old_points_and_skips_deletes(tmp_path: Path):
    (tmp_path / "a.md").write_text("# A\n\nfirst\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n\nsecond\n", encoding="utf-8")
    store = _MemoryStore([SyncStored("old.md", "stale")])
    embedder = _FakeEmbedder(fail_on="second")
    with pytest.raises(RuntimeError, match="embed failed"):
        run_ingest(tmp_path, store=store, embedder=embedder)
    assert "a.md" in store.files
    assert "old.md" in store.files
    assert "old.md" not in store.deleted


def test_main_exits_when_api_key_missing(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    def _boom(*_args, **_kwargs):
        raise AssertionError("qdrant opened")

    monkeypatch.setattr(
        "pegas_agent.knowledge.ingest.QdrantKnowledgeStore",
        _boom,
    )
    with pytest.raises(SystemExit) as caught:
        main([])
    assert caught.value.code == 1


def test_compose_file_runs_local_qdrant():
    data = yaml.safe_load(Path("docker-compose.yml").read_text())
    service = data["services"]["qdrant"]
    assert service["image"] == "qdrant/qdrant:latest"
    assert "6333:6333" in service["ports"]
    assert "6334:6334" in service["ports"]
    assert "qdrant_storage" in data["volumes"]


def test_demo_docs_match_the_spec_facts():
    names = sorted(path.name for path in DOCS.glob("*.md"))
    assert names == DOC_NAMES
    text = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(DOCS.glob("*.md"))
    )
    for phrase in (
        "$100,000",
        "$3,000",
        "$10.95",
        "4.25%",
        "20.99%",
        "$120",
        "4.49%",
        "4.75%",
        "6.75%",
        "5.10%",
        "100 King St W",
        "1250 Rene-Levesque Blvd W",
        "5000 Yonge St",
        "$10,000",
        "$2.00",
        "$5.00",
    ):
        assert phrase in text
    for path in sorted(DOCS.glob("*.md")):
        chunks = chunk_markdown(path.name, path.read_text(encoding="utf-8"))
        assert chunks
        assert chunks[0].text.startswith(chunks[0].title)


class _QueryEmbedder:
    def __init__(self) -> None:
        self.called = False

    def embed(self, texts: list[str], *, task_type: str) -> list[list[float]]:
        self.called = True
        assert task_type == "RETRIEVAL_QUERY"
        assert texts == ["mortgage rate"]
        return [[0.3, 0.4]]


class _SearchStore:
    def __init__(self, hits=None, error: Exception | None = None) -> None:
        self.hits = list(hits or [])
        self.error = error
        self.called = False
        self.limit = None

    def search(self, vector, *, limit: int = 4):
        self.called = True
        self.limit = limit
        if self.error:
            raise self.error
        return self.hits


def _patch_search(monkeypatch, embedder, store) -> None:
    monkeypatch.setattr(knowledge_tools, "get_embedder", lambda: embedder)
    monkeypatch.setattr(knowledge_tools, "get_store", lambda: store)


def test_blank_query_does_not_call_store(monkeypatch):
    embedder = _QueryEmbedder()
    store = _SearchStore()
    _patch_search(monkeypatch, embedder, store)
    result = search_bank_knowledge_tool("   ", None)
    assert result["status"] == ToolStatus.ERROR
    assert result["message"] == "Query is empty."
    assert store.called is False
    assert embedder.called is False


def test_search_maps_hits(monkeypatch):
    embedder = _QueryEmbedder()
    store = _SearchStore(
        hits=[
            SearchHit("mortgages.md", "Mortgages", "Fixed", "4.49%", 0.82),
            SearchHit("mortgages.md", "Mortgages", "Variable", "4.75%", 0.7),
        ]
    )
    _patch_search(monkeypatch, embedder, store)
    result = search_bank_knowledge_tool("mortgage rate", None)
    assert result["status"] == ToolStatus.OK
    assert result["matches"][0]["score"] == 0.82
    assert result["matches"][1]["heading"] == "Variable"
    assert store.limit == 4


def test_search_empty_matches_are_ok(monkeypatch):
    _patch_search(monkeypatch, _QueryEmbedder(), _SearchStore(hits=[]))
    result = search_bank_knowledge_tool("mortgage rate", None)
    assert result == {"status": ToolStatus.OK, "matches": []}


def test_search_store_error_is_unavailable(monkeypatch):
    store = _SearchStore(error=StoreError("Knowledge search is unavailable."))
    _patch_search(monkeypatch, _QueryEmbedder(), store)
    result = search_bank_knowledge_tool("mortgage rate", None)
    assert result["status"] == ToolStatus.ERROR
    assert result["message"] == "Knowledge search is unavailable."


def _tool_names(agent) -> list[str]:
    names: list[str] = []
    for tool in agent.tools:
        name = getattr(tool, "name", None)
        if name:
            names.append(name)
            continue
        func = getattr(tool, "func", None)
        if func is not None:
            names.append(func.__name__)
            continue
        if callable(tool) and hasattr(tool, "__name__"):
            names.append(tool.__name__)
    return names


def test_knowledge_agent_uses_search_and_drops_static_rates():
    agent = build_knowledge_agent()
    names = _tool_names(agent)
    assert "search_bank_knowledge_tool" in names
    assert "complete_current_task_tool" in names
    instruction = agent.instruction
    assert "4.49%" not in instruction
    assert "PEGAS_BANK_KNOWLEDGE" not in instruction
    assert "search_bank_knowledge_tool" in instruction


def test_registry_catalog_mentions_etransfer_and_atm():
    catalog = load_registry().render_supported_operations_catalog()
    etransfer = (
        "Interac e-Transfer limits ($3,000 per transfer, $10,000 per day)"
    )
    assert etransfer in catalog
    atm = (
        "Pegas ATMs free, other Canadian bank ATMs $2.00, "
        "international ATMs $5.00"
    )
    assert atm in catalog