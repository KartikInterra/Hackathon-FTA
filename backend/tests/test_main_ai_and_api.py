import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

import main


@pytest.fixture()
def api_client(isolated_chroma, monkeypatch):
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setattr(main, "seed_initial_sops", lambda: None)
    return TestClient(main.app)


def _signup(client: TestClient, name: str, email: str, password: str = "pass1234"):
    res = client.post(
        "/api/auth/signup",
        json={"full_name": name, "email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    return data["user"], {"Authorization": f"Bearer {data['access_token']}"}


# -------------------- AI / Prompt / Fallback Unit Tests --------------------


def test_diagnosis_prompt_variable_substitution():
    messages = main._diagnosis_prompt.format_messages(
        service="payment-worker",
        log="ERROR: HTTP 504",
        cpu=31.5,
        mem=64.0,
        sop="SOP-103: Payment Gateway 504 Timeout",
    )
    assert len(messages) == 2
    assert "root_cause" in messages[0].content
    assert "payment-worker" in messages[1].content
    assert "ERROR: HTTP 504" in messages[1].content
    assert "CPU=31.5% Mem=64.0%" in messages[1].content
    assert "SOP-103" in messages[1].content


@pytest.mark.parametrize(
    "service,log,expected_risk,expected_tool",
    [
        ("api-gateway-cache", "Redis CacheOverflowException 95%", "LOW", "clear_cache"),
        ("catalog-worker", "HTTP 502 worker hang", "LOW", "restart_service"),
        ("orders-postgres-db", "PostgreSQL remaining connection slots", "MEDIUM", "reset_db_pool"),
        ("payment-worker", "HTTP 504 Gateway Timeout on /api/payment", "MEDIUM", "restart_service"),
        ("checkout-service", "FATAL NullPointerException line 142", "HIGH", "create_github_pr"),
        ("", "", "HIGH", "create_github_pr"),
    ],
)
def test_fallback_diagnosis_covers_all_categories_and_empty_input(
    service, log, expected_risk, expected_tool
):
    diag = main._fallback_diagnosis(service, log)
    assert diag["risk_level"] == expected_risk
    assert diag["recommended_tool"] == expected_tool
    assert diag["root_cause"]
    assert diag["blast_radius"]
    assert diag["action_summary"]


def test_run_agent_pipeline_parses_structured_json_and_caches(isolated_chroma, monkeypatch):
    llm_payload = {
        "root_cause": "Cache key explosion",
        "risk_level": "low",  # tests normalization to uppercase LOW
        "blast_radius": "10 users/min",
        "recommended_tool": "clear_cache",
        "action_summary": "Flush non-critical keys",
    }
    mock_chain = MagicMock()
    mock_chain.invoke.return_value = SimpleNamespace(content=json.dumps(llm_payload))
    monkeypatch.setattr(main, "_diagnosis_chain", mock_chain)

    inc1 = main.run_agent_pipeline("api-gateway-cache", "Redis cache memory full")
    inc2 = main.run_agent_pipeline("api-gateway-cache", "Redis cache memory full")

    assert mock_chain.invoke.call_count == 1  # Second run hit _diagnosis_cache
    assert inc1["diagnosis"]["risk_level"] == "LOW"
    assert inc1["status"] == "RESOLVED"
    assert inc2["id"] != inc1["id"]


def test_run_agent_pipeline_parses_multimodal_blocks_and_markdown_fences(isolated_chroma, monkeypatch):
    blocks = [
        {"type": "text", "text": "```json\n"},
        {
            "type": "text",
            "text": json.dumps(
                {
                    "root_cause": "DB pool full",
                    "risk_level": "UNKNOWN_LEVEL",  # normalized to MEDIUM
                    "blast_radius": "50 users/min",
                    "recommended_tool": "reset_db_pool",
                    "action_summary": "Reset DB pool",
                }
            ),
        },
        "\n```",
    ]
    mock_chain = MagicMock()
    mock_chain.invoke.return_value = SimpleNamespace(content=blocks)
    monkeypatch.setattr(main, "_diagnosis_chain", mock_chain)

    inc = main.run_agent_pipeline("orders-postgres-db", "DBQueryTimeoutException")
    assert inc["diagnosis"]["risk_level"] == "MEDIUM"
    assert inc["status"] == "AWAITING_ASSIGNMENT"
    assert inc["jira_ticket"] is not None


@pytest.mark.parametrize(
    "chain_behavior",
    [
        SimpleNamespace(content="not valid json at all"),
        SimpleNamespace(content=""),
        SimpleNamespace(content=[]),
        TimeoutError("LLM request timed out after 6.0s"),
        RuntimeError("429 ResourceExhausted: Rate limit exceeded"),
    ],
)
def test_run_agent_pipeline_recovers_from_llm_failures_and_malformed_outputs(
    isolated_chroma, monkeypatch, chain_behavior
):
    mock_chain = MagicMock()
    if isinstance(chain_behavior, Exception):
        mock_chain.invoke.side_effect = chain_behavior
    else:
        mock_chain.invoke.return_value = chain_behavior
    monkeypatch.setattr(main, "_diagnosis_chain", mock_chain)

    inc = main.run_agent_pipeline("payment-worker", "ERROR: HTTP 504 on /api/payment")
    assert inc["diagnosis"]["risk_level"] == "MEDIUM"
    assert inc["jira_ticket"]["ticket_id"].startswith("FTA-")
    assert inc["status"] == "AWAITING_ASSIGNMENT"


def test_run_agent_pipeline_handles_large_stack_trace_and_cache_eviction(isolated_chroma, monkeypatch):
    mock_chain = MagicMock()
    mock_chain.invoke.return_value = SimpleNamespace(
        content=json.dumps(
            {
                "root_cause": "NPE in checkout",
                "risk_level": "HIGH",
                "blast_radius": "300 users/min",
                "recommended_tool": "create_github_pr",
                "action_summary": "Open PR",
            }
        )
    )
    monkeypatch.setattr(main, "_diagnosis_chain", mock_chain)

    # Fill _diagnosis_cache to eviction threshold (128)
    for i in range(128):
        main._diagnosis_cache[f"k{i}"] = {"risk_level": "LOW"}

    huge_log = "FATAL: NullPointerException\n" + ("  at module.fn(file.py:10)\n" * 500)
    inc = main.run_agent_pipeline("checkout-service", huge_log)
    assert inc["diagnosis"]["risk_level"] == "HIGH"
    assert inc["github_pr"] is not None
    assert len(main._diagnosis_cache) == 1


# -------------------- Auth, RBAC & API Integration Tests --------------------


def test_auth_bootstrap_signup_validation_login_and_me(api_client):
    assert api_client.get("/api/auth/bootstrap-status").json() == {"is_first_user": True}

    # Validation failures
    assert api_client.post(
        "/api/auth/signup",
        json={"full_name": "   ", "email": "a@fta.dev", "password": "pass1234"},
    ).status_code == 400
    assert api_client.post(
        "/api/auth/signup",
        json={"full_name": "Alice", "email": "a@fta.dev", "password": "123"},
    ).status_code == 400

    # First user becomes MANAGER
    mgr, mgr_hdr = _signup(api_client, "Alice", "alice@fta.dev")
    assert mgr["role"] == "MANAGER"
    assert api_client.get("/api/auth/bootstrap-status").json() == {"is_first_user": False}

    # Duplicate email -> 409
    assert api_client.post(
        "/api/auth/signup",
        json={"full_name": "Alice Dup", "email": "ALICE@fta.dev", "password": "pass1234"},
    ).status_code == 409

    # Login failures & success
    assert api_client.post(
        "/api/auth/login", json={"email": "alice@fta.dev", "password": "wrong"}
    ).status_code == 401
    assert api_client.post(
        "/api/auth/login", json={"email": "nobody@fta.dev", "password": "pass1234"}
    ).status_code == 401

    login_res = api_client.post(
        "/api/auth/login", json={"email": "alice@fta.dev", "password": "pass1234"}
    )
    assert login_res.status_code == 200
    assert "dashboard" in login_res.json()
    assert set(login_res.json()["dashboard"].keys()) == {
        "metrics",
        "incidents",
        "jira_tickets",
        "emails",
        "employees",
        "terminal_snapshot",
        "chroma_logs",
    }
    assert api_client.get("/api/dashboard").status_code == 401
    dash_res = api_client.get("/api/dashboard", headers=mgr_hdr)
    assert dash_res.status_code == 200
    assert dash_res.json()["metrics"]["status"] == "HEALTHY"
    assert api_client.get("/api/auth/me", headers=mgr_hdr).json()["email"] == "alice@fta.dev"


def test_simulation_validation_and_rbac_boundaries(api_client, monkeypatch):
    mock_chain = MagicMock()
    mock_chain.invoke.side_effect = RuntimeError("offline")
    monkeypatch.setattr(main, "_diagnosis_chain", mock_chain)

    _signup(api_client, "Alice", "alice@fta.dev")
    emp, emp_hdr = _signup(api_client, "Bob", "bob@fta.dev")
    assert emp["role"] == "EMPLOYEE"

    # Unauthenticated requests rejected
    assert api_client.get("/api/metrics").status_code == 401
    assert api_client.get("/api/incidents").status_code == 401

    # Employee blocked from manager-only endpoints
    assert api_client.get("/api/users/employees", headers=emp_hdr).status_code == 403
    assert api_client.post("/api/simulate-failure", json={"scenario": "CACHE_OVERFLOW"}, headers=emp_hdr).status_code == 403
    assert api_client.post("/api/terminal/ingest", json={"service": "s", "log_line": "err"}, headers=emp_hdr).status_code == 403


def test_full_manager_to_developer_jira_email_approval_and_manual_workflows(api_client, monkeypatch):
    mock_chain = MagicMock()
    mock_chain.invoke.side_effect = RuntimeError("offline")
    monkeypatch.setattr(main, "_diagnosis_chain", mock_chain)

    _, mgr_hdr = _signup(api_client, "Alice Mgr", "alice@fta.dev")
    bob, bob_hdr = _signup(api_client, "Bob Dev", "bob@fta.dev")
    charlie, charlie_hdr = _signup(api_client, "Charlie Dev", "charlie@fta.dev")

    # Invalid scenario & empty terminal log
    assert api_client.post("/api/simulate-failure", json={"scenario": "BAD"}, headers=mgr_hdr).status_code == 400
    assert api_client.post("/api/terminal/ingest", json={"service": "app", "log_line": "   "}, headers=mgr_hdr).status_code == 400

    # LOW risk auto-resolves
    low = api_client.post("/api/simulate-failure", json={"scenario": "CACHE_OVERFLOW"}, headers=mgr_hdr).json()
    assert low["status"] == "RESOLVED"
    assert low["jira_ticket"] is None

    # MEDIUM risk raises unassigned Jira
    med = api_client.post("/api/simulate-failure", json={"scenario": "DATABASE_TIMEOUT"}, headers=mgr_hdr).json()
    assert med["status"] == "AWAITING_ASSIGNMENT"
    t_med = med["jira_ticket"]["ticket_id"]

    # Cannot approve before Manager assigns developer
    assert api_client.post(
        f"/api/approve-action/{med['id']}",
        json={"approved": True, "save_to_kb": True},
        headers=mgr_hdr,
    ).status_code == 400

    # Assignment validation errors
    assert api_client.post(f"/api/jira-tickets/{t_med}/assign", json={"employee_id": 999}, headers=mgr_hdr).status_code == 404
    assert api_client.post(f"/api/jira-tickets/{t_med}/assign", json={"employee_id": 1}, headers=mgr_hdr).status_code == 404  # Manager cannot be assigned
    assert api_client.post("/api/jira-tickets/FTA-999/assign", json={"employee_id": bob["id"]}, headers=mgr_hdr).status_code == 404
    assert api_client.post(f"/api/jira-tickets/{t_med}/assign", json={"employee_id": bob["id"]}, headers=bob_hdr).status_code == 403

    # Manager assigns Bob -> Email logged & Jira assigned
    assigned = api_client.post(
        f"/api/jira-tickets/{t_med}/assign",
        json={"employee_id": bob["id"]},
        headers=mgr_hdr,
    ).json()
    assert assigned["status"] == "AWAITING_APPROVAL"
    assert t_med in assigned["email_notification"]
    assert "bob@fta.dev" in assigned["email_notification"]

    # Role-scoped visibility: Manager sees all, Bob sees 1, Charlie sees 0
    assert len(api_client.get("/api/jira-tickets", headers=mgr_hdr).json()) == 1
    assert len(api_client.get("/api/jira-tickets", headers=bob_hdr).json()) == 1
    assert len(api_client.get("/api/jira-tickets", headers=charlie_hdr).json()) == 0
    assert len(api_client.get("/api/incidents", headers=charlie_hdr).json()) == 0

    # Charlie cannot act on Bob's incident
    assert api_client.post(
        f"/api/approve-action/{med['id']}",
        json={"approved": True, "save_to_kb": True},
        headers=charlie_hdr,
    ).status_code == 403

    # Bob approves -> Agent resolves immediately & closes Jira
    resolved = api_client.post(
        f"/api/approve-action/{med['id']}",
        json={"approved": True, "save_to_kb": True},
        headers=bob_hdr,
    ).json()
    assert resolved["status"] == "RESOLVED"
    assert resolved["jira_ticket"]["status"] == "DONE (AGENT RESOLVED)"

    # HIGH risk via terminal ingest -> Assign Charlie -> Reject -> Manual Resolve
    high = api_client.post(
        "/api/terminal/ingest",
        json={"service": "checkout-service", "log_line": "FATAL: NullPointerException in checkout_service.py"},
        headers=mgr_hdr,
    ).json()
    assert high["diagnosis"]["risk_level"] == "HIGH"
    assert api_client.get("/api/metrics", headers=mgr_hdr).json()["status"] == "CRITICAL ALERT"

    t_high = high["jira_ticket"]["ticket_id"]
    api_client.post(f"/api/jira-tickets/{t_high}/assign", json={"employee_id": charlie["id"]}, headers=mgr_hdr)

    rejected = api_client.post(
        f"/api/approve-action/{high['id']}",
        json={"approved": False, "save_to_kb": False},
        headers=charlie_hdr,
    ).json()
    assert rejected["status"] == "REJECTED"
    assert rejected["jira_ticket"]["status"] == "IN_PROGRESS (MANUAL FIX)"

    # Non-existent incident -> 404
    assert api_client.post(
        "/api/approve-action/nope", json={"approved": True}, headers=mgr_hdr
    ).status_code == 404
    assert api_client.post(
        "/api/manual-resolve/nope", json={"resolution_notes": "fixed"}, headers=mgr_hdr
    ).status_code == 404

    manual = api_client.post(
        f"/api/manual-resolve/{high['id']}",
        json={"resolution_notes": "Added null guard"},
        headers=charlie_hdr,
    ).json()
    assert manual["status"] == "RESOLVED"
    assert manual["jira_ticket"]["status"] == "DONE (MANUAL FIX)"
    assert api_client.get("/api/metrics", headers=mgr_hdr).json()["status"] == "HEALTHY"

    # Emails, terminal metrics, and Chroma logs endpoints
    assert len(api_client.get("/api/emails", headers=bob_hdr).json()) >= 1
    assert len(api_client.get("/api/emails", headers=mgr_hdr).json()) >= 4
    term = api_client.get("/api/terminal/metrics", headers=mgr_hdr).json()
    assert len(term["logs"]) == 3
    chroma = api_client.get("/api/chroma/logs", headers=mgr_hdr).json()
    assert len(chroma) == 3


def test_alertmanager_webhook_empty_and_valid_payload(api_client, monkeypatch):
    mock_chain = MagicMock()
    mock_chain.invoke.side_effect = RuntimeError("offline")
    monkeypatch.setattr(main, "_diagnosis_chain", mock_chain)

    empty = api_client.post("/api/webhooks/alertmanager", json={"alerts": []})
    assert empty.status_code == 200
    assert empty.json() == {"message": "No alerts in payload"}

    valid = api_client.post(
        "/api/webhooks/alertmanager",
        json={
            "alerts": [
                {
                    "labels": {"service": "catalog-worker"},
                    "annotations": {"summary": "HTTP 502 worker hang detected"},
                }
            ]
        },
    )
    assert valid.status_code == 200
    assert valid.json()["service"] == "catalog-worker"
    assert valid.json()["status"] == "RESOLVED"
