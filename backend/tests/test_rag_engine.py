from unittest.mock import MagicMock
import rag_engine


def test_seed_initial_sops_missing_file_prints_warning(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rag_engine, "RUNBOOKS_PATH", str(tmp_path / "does_not_exist.md"))
    rag_engine.seed_initial_sops()
    captured = capsys.readouterr()
    assert "runbooks.md not found" in captured.out


def test_seed_initial_sops_caches_hash_and_resyncs_on_change(isolated_chroma, monkeypatch):
    sop_col = isolated_chroma["sop_col"]
    assert sop_col.count() == 4
    assert isolated_chroma["hash_file"].exists()

    # Unchanged runbooks.md skips upsert and calls warmup_embeddings
    upsert_spy = MagicMock(wraps=sop_col.upsert)
    warmup_spy = MagicMock()
    monkeypatch.setattr(sop_col, "upsert", upsert_spy)
    monkeypatch.setattr(rag_engine, "warmup_embeddings", warmup_spy)

    rag_engine.seed_initial_sops()
    upsert_spy.assert_not_called()
    warmup_spy.assert_called_once()

    # Modifying runbooks.md triggers re-upsert
    isolated_chroma["runbooks_file"].write_text(
        "# SOP-101: Updated SOP\n- Action: clear_cache\n",
        encoding="utf-8",
    )
    rag_engine.seed_initial_sops()
    upsert_spy.assert_called_once()
    assert "Updated SOP" in sop_col.store["sop_1"]


def test_retrieve_sop_lru_cache_and_empty_results(isolated_chroma, monkeypatch):
    sop_col = isolated_chroma["sop_col"]
    query_spy = MagicMock(wraps=sop_col.query)
    monkeypatch.setattr(sop_col, "query", query_spy)

    res1 = rag_engine.retrieve_sop("Redis CacheOverflowException")
    res2 = rag_engine.retrieve_sop("Redis CacheOverflowException")
    assert "Cache" in res1
    assert res1 == res2
    assert query_spy.call_count == 1  # Second call served from LRU cache

    # Empty collection returns fallback escalation message
    sop_col.store.clear()
    rag_engine.retrieve_sop.cache_clear()
    assert (
        rag_engine.retrieve_sop("unknown log")
        == "No matching SOP found. Escalate to L2 Support."
    )


def test_add_new_learning_sync_and_async_clear_cache(isolated_chroma):
    rag_engine.retrieve_sop("Redis cache")
    assert rag_engine.retrieve_sop.cache_info().currsize >= 1

    new_id = rag_engine.add_new_learning(
        "SOP-Learned-1",
        "Memory spike in worker",
        "Restart worker gracefully",
    )
    assert new_id.startswith("sop_learned_")
    assert rag_engine.retrieve_sop.cache_info().currsize == 0

    rag_engine.add_new_learning_async("SOP-Learned-2", "Timeout", "Reset pool")
    rag_engine.flush_chroma_writes(timeout=2.0)
    assert isolated_chroma["sop_col"].count() >= 6


def test_log_incident_to_chroma_async_and_sorted_retrieval(isolated_chroma):
    rag_engine.log_incident_to_chroma_async(
        incident_id="aaa111",
        service="payment-worker",
        error_log="HTTP 504",
        risk_level="MEDIUM",
        status="AWAITING_APPROVAL",
        root_cause="Pool exhausted",
        action_summary="Restart service",
        jira_ticket_id="FTA-101",
        terminal_cpu=42.5,
        terminal_mem=65.0,
    )
    rag_engine.log_incident_to_chroma(
        incident_id="bbb222",
        service="api-gateway-cache",
        error_log="Cache full",
        risk_level="LOW",
        status="RESOLVED",
        root_cause="Redis 95%",
        action_summary="Cleared cache",
        jira_ticket_id=None,
    )

    logs = rag_engine.get_recent_chroma_logs(limit=1)
    assert len(logs) == 1

    all_logs = rag_engine.get_recent_chroma_logs(limit=10)
    assert len(all_logs) == 2
    by_id = {entry["incident_id"]: entry for entry in all_logs}
    assert by_id["aaa111"]["jira_ticket_id"] == "FTA-101"
    assert "Jira: N/A" in by_id["bbb222"]["document"]


def test_flush_chroma_writes_handles_failed_future(monkeypatch):
    bad_future = rag_engine._chroma_executor.submit(lambda: 1 / 0)
    rag_engine._track_future(bad_future)
    rag_engine.flush_chroma_writes(timeout=2.0)  # Must not propagate ZeroDivisionError
