import os
from typing import Dict, List
from unittest.mock import MagicMock

import pytest

import database
import main
import rag_engine


@pytest.fixture(autouse=True)
def isolated_sqlite(tmp_path, monkeypatch):
    """Isolates every test to a clean temporary SQLite database."""
    test_db = str(tmp_path / "test_failure_agent.db")
    monkeypatch.setattr(database, "DB_PATH", test_db)
    database.init_db()
    yield test_db


@pytest.fixture()
def isolated_chroma(tmp_path, monkeypatch):
    """Isolates ChromaDB collections and runbooks state per test without slow ONNX downloads."""
    fake_sops: Dict[str, str] = {}
    fake_logs: Dict[str, Dict] = {}

    class FakeCollection:
        def __init__(self, store: Dict, is_logs: bool = False):
            self.store = store
            self.is_logs = is_logs

        def count(self) -> int:
            return len(self.store)

        def upsert(self, documents: List[str], ids: List[str], metadatas=None):
            for i, doc_id in enumerate(ids):
                if self.is_logs:
                    self.store[doc_id] = {
                        "document": documents[i],
                        "metadata": metadatas[i] if metadatas else {},
                    }
                else:
                    self.store[doc_id] = documents[i]

        def query(self, query_texts: List[str], n_results: int = 1):
            if not self.store:
                return {"documents": [[]]}
            query = (query_texts[0] if query_texts else "").lower()
            docs = list(self.store.values())
            for doc in docs:
                if ("cache" in query or "redis" in query) and "Cache" in doc:
                    return {"documents": [[doc]]}
                if ("504" in query or "payment" in query) and "Payment" in doc:
                    return {"documents": [[doc]]}
                if ("postgres" in query or "database" in query or "db" in query) and "Database" in doc:
                    return {"documents": [[doc]]}
                if ("nullpointer" in query or "checkout" in query) and "Checkout" in doc:
                    return {"documents": [[doc]]}
            return {"documents": [[docs[0]]]}

        def get(self):
            if not self.is_logs:
                return {"ids": list(self.store.keys()), "documents": list(self.store.values()), "metadatas": []}
            return {
                "ids": list(self.store.keys()),
                "documents": [v["document"] for v in self.store.values()],
                "metadatas": [v["metadata"] for v in self.store.values()],
            }

    sop_col = FakeCollection(fake_sops, is_logs=False)
    log_col = FakeCollection(fake_logs, is_logs=True)

    runbooks_file = tmp_path / "runbooks.md"
    runbooks_file.write_text(
        "# SOP-101: API Cache Overflow\n- Action: clear_cache\n\n"
        "# SOP-103: Payment Gateway 504 Timeout\n- Action: restart_service\n\n"
        "# SOP-104: Database Connection Pool Timeout\n- Action: reset_db_pool\n\n"
        "# SOP-105: Checkout NullPointer Exception\n- Action: create_github_pr\n",
        encoding="utf-8",
    )
    chroma_dir = tmp_path / "chroma_db"
    hash_file = chroma_dir / ".runbooks_sha256"

    monkeypatch.setattr(rag_engine, "collection", sop_col)
    monkeypatch.setattr(rag_engine, "incident_logs_collection", log_col)
    monkeypatch.setattr(rag_engine, "CHROMA_DIR", str(chroma_dir))
    monkeypatch.setattr(rag_engine, "RUNBOOKS_PATH", str(runbooks_file))
    monkeypatch.setattr(rag_engine, "RUNBOOKS_HASH_PATH", str(hash_file))
    monkeypatch.setattr(rag_engine, "default_ef", MagicMock(return_value=[[0.1, 0.2]]))

    rag_engine.retrieve_sop.cache_clear()
    main._diagnosis_cache.clear()
    rag_engine.seed_initial_sops()
    yield {"sop_col": sop_col, "log_col": log_col, "runbooks_file": runbooks_file, "hash_file": hash_file}
    rag_engine.flush_chroma_writes(timeout=2.0)
    rag_engine.retrieve_sop.cache_clear()
    main._diagnosis_cache.clear()
