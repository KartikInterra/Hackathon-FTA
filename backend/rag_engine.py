from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
import hashlib
import os
import threading
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.utils import embedding_functions

CHROMA_DIR = os.path.join(os.path.dirname(__file__), "chroma_db")
RUNBOOKS_PATH = os.path.join(os.path.dirname(__file__), "runbooks.md")
RUNBOOKS_HASH_PATH = os.path.join(CHROMA_DIR, ".runbooks_sha256")

chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
default_ef = embedding_functions.DefaultEmbeddingFunction()

collection = chroma_client.get_or_create_collection(
    name="company_sops",
    embedding_function=default_ef,
)

incident_logs_collection = chroma_client.get_or_create_collection(
    name="incident_logs",
    embedding_function=default_ef,
)

# Single-worker serialized executor so ChromaDB SQLite writes stay thread-safe and non-blocking
_chroma_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="chroma-writer")
_pending_lock = threading.Lock()
_last_write_future: Optional[Future[Any]] = None


def _track_future(future: Future[Any]) -> Future[Any]:
    global _last_write_future
    with _pending_lock:
        _last_write_future = future
    return future


def flush_chroma_writes(timeout: float = 2.0) -> None:
    """Waits briefly for the latest queued ChromaDB write so reads stay consistent."""
    with _pending_lock:
        fut = _last_write_future
    if fut and not fut.done():
        try:
            fut.result(timeout=timeout)
        except Exception:
            pass


def warmup_embeddings() -> None:
    """Pre-loads the ONNX embedding model in the background at server startup."""
    def _warm() -> None:
        try:
            default_ef(["warmup"])
        except Exception:
            pass

    _track_future(_chroma_executor.submit(_warm))


def seed_initial_sops() -> None:
    """Syncs runbooks.md SOP sections into ChromaDB only if runbooks.md changed."""
    if not os.path.exists(RUNBOOKS_PATH):
        print("Warning: runbooks.md not found!")
        return

    with open(RUNBOOKS_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    existing_hash = ""
    if os.path.exists(RUNBOOKS_HASH_PATH):
        try:
            with open(RUNBOOKS_HASH_PATH, "r", encoding="utf-8") as hf:
                existing_hash = hf.read().strip()
        except Exception:
            existing_hash = ""

    sections = [s.strip() for s in content.split("# SOP-") if s.strip()]
    if existing_hash == content_hash and collection.count() >= len(sections):
        warmup_embeddings()
        return

    documents: List[str] = []
    ids: List[str] = []
    for idx, sec in enumerate(sections):
        documents.append(f"SOP-{sec}")
        ids.append(f"sop_{idx + 1}")

    if documents:
        collection.upsert(documents=documents, ids=ids)
        os.makedirs(CHROMA_DIR, exist_ok=True)
        with open(RUNBOOKS_HASH_PATH, "w", encoding="utf-8") as hf:
            hf.write(content_hash)
        retrieve_sop.cache_clear()
        print(f"Synced {len(documents)} SOPs into ChromaDB.")


@lru_cache(maxsize=256)
def retrieve_sop(error_log: str) -> str:
    """Finds the closest matching SOP from ChromaDB with in-memory LRU caching."""
    results = collection.query(query_texts=[error_log], n_results=1)
    if results.get("documents") and results["documents"][0]:
        return results["documents"][0][0]
    return "No matching SOP found. Escalate to L2 Support."


def add_new_learning(sop_title: str, error_pattern: str, resolution: str) -> str:
    """Self-learning: Adds newly approved fix into ChromaDB."""
    new_doc = (
        f"{sop_title}\n"
        f"- Error Pattern: {error_pattern}\n"
        f"- Risk Level: LOW\n"
        f"- Action: {resolution}"
    )
    new_id = f"sop_learned_{collection.count() + 1}"
    collection.upsert(documents=[new_doc], ids=[new_id])
    retrieve_sop.cache_clear()
    return new_id


def add_new_learning_async(sop_title: str, error_pattern: str, resolution: str) -> None:
    """Queues self-learning SOP upsert in background so HTTP response returns immediately."""
    _track_future(_chroma_executor.submit(add_new_learning, sop_title, error_pattern, resolution))


def log_incident_to_chroma(
    incident_id: str,
    service: str,
    error_log: str,
    risk_level: str,
    status: str,
    root_cause: str,
    action_summary: str,
    jira_ticket_id: Optional[str] = None,
    terminal_cpu: Optional[float] = None,
    terminal_mem: Optional[float] = None,
) -> None:
    """Logs terminal-tracked incidents and outcomes into ChromaDB for semantic recall."""
    logged_at = datetime.now().isoformat(timespec="seconds")
    doc = (
        f"Incident {incident_id} | Service: {service} | Risk: {risk_level} | Status: {status}\n"
        f"Error: {error_log}\n"
        f"Root Cause: {root_cause}\n"
        f"Resolution: {action_summary}\n"
        f"Jira: {jira_ticket_id or 'N/A'} | Terminal CPU: {terminal_cpu}% | Mem: {terminal_mem}%"
    )
    metadata: Dict[str, Any] = {
        "incident_id": incident_id,
        "service": service,
        "risk_level": risk_level,
        "status": status,
        "jira_ticket_id": jira_ticket_id or "",
        "logged_at": logged_at,
    }
    incident_logs_collection.upsert(
        documents=[doc],
        metadatas=[metadata],
        ids=[f"inc_{incident_id}"],
    )


def log_incident_to_chroma_async(
    incident_id: str,
    service: str,
    error_log: str,
    risk_level: str,
    status: str,
    root_cause: str,
    action_summary: str,
    jira_ticket_id: Optional[str] = None,
    terminal_cpu: Optional[float] = None,
    terminal_mem: Optional[float] = None,
) -> None:
    """Non-blocking ChromaDB incident embedding & log writer."""
    _track_future(
        _chroma_executor.submit(
            log_incident_to_chroma,
            incident_id,
            service,
            error_log,
            risk_level,
            status,
            root_cause,
            action_summary,
            jira_ticket_id,
            terminal_cpu,
            terminal_mem,
        )
    )


def get_recent_chroma_logs(limit: int = 15, wait_for_pending: bool = True) -> List[Dict[str, Any]]:
    """Returns recent incident embeddings/logs stored in ChromaDB."""
    if wait_for_pending:
        flush_chroma_writes(timeout=1.5)
    data = incident_logs_collection.get()
    ids = data.get("ids") or []
    docs = data.get("documents") or []
    metas = data.get("metadatas") or []

    entries: List[Dict[str, Any]] = []
    for idx, doc_id in enumerate(ids):
        meta = metas[idx] if idx < len(metas) and metas[idx] else {}
        entries.append(
            {
                "id": doc_id,
                "document": docs[idx] if idx < len(docs) else "",
                "incident_id": meta.get("incident_id", ""),
                "service": meta.get("service", ""),
                "risk_level": meta.get("risk_level", ""),
                "status": meta.get("status", ""),
                "jira_ticket_id": meta.get("jira_ticket_id", ""),
                "logged_at": meta.get("logged_at", ""),
            }
        )

    entries.sort(key=lambda item: item.get("logged_at", ""), reverse=True)
    return entries[:limit]
