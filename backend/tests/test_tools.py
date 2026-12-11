import smtplib
from unittest.mock import MagicMock
import requests

import database
import tools


def test_remediation_tool_strings():
    assert "restarted successfully" in tools.restart_service("payment-worker")
    assert "Cache 'api-gateway-cache' cleared" in tools.clear_cache("api-gateway-cache")
    assert "drained and reset" in tools.reset_db_pool("orders-postgres-db")
    pr = tools.create_github_pr("checkout_service.py", "Null check")
    assert "https://github.com/" in pr and "checkout_service.py" in pr


def test_create_jira_ticket_local_and_severity_priority_and_truncation():
    long_cause = "X" * 150
    t1 = tools.create_jira_ticket(
        incident_id="inc1",
        service_name="checkout-service",
        severity="high",
        root_cause=long_cause,
        action_summary="Patch NPE",
        matched_sop="",
    )
    assert t1["ticket_id"] == "FTA-101"
    assert t1["priority"] == "Highest"
    assert t1["severity"] == "HIGH"
    assert t1["sop_reference"] == "SOP-Matched"
    assert t1["assignee_id"] is None
    assert len(t1["title"]) <= len("[HIGH] checkout-service: ") + 90

    t2 = tools.create_jira_ticket(
        incident_id="inc2",
        service_name="payment-worker",
        severity="MEDIUM",
        root_cause="Timeout",
        action_summary="Restart",
        matched_sop="SOP-103: Payment Gateway\n- Risk: MEDIUM",
    )
    assert t2["ticket_id"] == "FTA-102"
    assert t2["priority"] == "High"
    assert t2["sop_reference"] == "SOP-103: Payment Gateway"


def test_create_jira_ticket_external_api_success_and_timeout_fallback(monkeypatch):
    monkeypatch.setenv("JIRA_URL", "https://example.atlassian.net")
    monkeypatch.setenv("JIRA_EMAIL", "bot@example.com")
    monkeypatch.setenv("JIRA_API_TOKEN", "secret-token")
    monkeypatch.setenv("JIRA_PROJECT_KEY", "ENG")

    ok_resp = MagicMock(ok=True)
    ok_resp.json.return_value = {"key": "ENG-77"}
    monkeypatch.setattr(tools.requests, "post", MagicMock(return_value=ok_resp))

    t_ext = tools.create_jira_ticket("inc3", "api", "MEDIUM", "Err", "Fix", "SOP-1")
    assert t_ext["ticket_id"] == "ENG-77"
    assert t_ext["url"] == "https://example.atlassian.net/browse/ENG-77"

    # Network failure falls back cleanly to local FTA-* ticket
    monkeypatch.setattr(
        tools.requests,
        "post",
        MagicMock(side_effect=requests.Timeout("Jira API timed out")),
    )
    t_fallback = tools.create_jira_ticket("inc4", "api", "MEDIUM", "Err2", "Fix", "SOP-1")
    assert t_fallback["ticket_id"].startswith("FTA-")


def test_update_jira_ticket_status_edge_cases():
    assert tools.update_jira_ticket_status(None, "DONE") is None
    assert tools.update_jira_ticket_status("", "DONE") is None
    assert tools.update_jira_ticket_status("FTA-9999", "DONE") is None

    t = tools.create_jira_ticket("inc1", "db", "MEDIUM", "Err", "Fix", "SOP-104")
    dev = {"id": 5, "full_name": "Bob", "email": "bob@fta.dev"}

    updated = tools.update_jira_ticket_status(t["ticket_id"], "ASSIGNED", assignee=dev)
    assert updated["assignee_id"] == 5
    assert updated["assignee_name"] == "Bob"
    assert updated["status"] == "ASSIGNED"

    closed = tools.update_jira_ticket_status(t["ticket_id"], "DONE (AGENT RESOLVED)")
    assert closed["status"] == "DONE (AGENT RESOLVED)"
    assert closed["assignee_id"] == 5


def test_send_email_notification_local_and_smtp_success_and_failure(monkeypatch):
    # Local mode (no SMTP configured)
    for var in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS"):
        monkeypatch.delenv(var, raising=False)

    res = tools.send_email_notification("dev@fta.dev", "Dev", "Jira FTA-101", "Error body")
    assert "[Email LOCAL_MAILBOX]" in res
    conn = database.get_connection()
    rows = conn.execute("SELECT * FROM email_logs").fetchall()
    conn.close()
    assert len(rows) == 1
    assert rows[0]["delivery_mode"] == "LOCAL_MAILBOX"

    # SMTP configured -> synchronous submission via mocked executor
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "sender@example.com")
    monkeypatch.setenv("SMTP_PASS", "app-pass")

    smtp_instance = MagicMock()
    smtp_ctx = MagicMock()
    smtp_ctx.__enter__.return_value = smtp_instance
    smtp_cls = MagicMock(return_value=smtp_ctx)
    monkeypatch.setattr(tools.smtplib, "SMTP", smtp_cls)
    monkeypatch.setattr(tools._mail_executor, "submit", lambda fn, *a: fn(*a))

    res2 = tools.send_email_notification("dev@fta.dev", "Dev", "Subject 2", "Body 2")
    assert "[Email SMTP_QUEUED]" in res2
    smtp_instance.starttls.assert_called_once()
    smtp_instance.login.assert_called_once_with("sender@example.com", "app-pass")
    smtp_instance.send_message.assert_called_once()

    conn = database.get_connection()
    latest = conn.execute("SELECT * FROM email_logs ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    assert latest["delivery_mode"] == "SMTP_SENT"

    # SMTP error updates delivery_mode without raising
    monkeypatch.setattr(
        tools.smtplib,
        "SMTP",
        MagicMock(side_effect=smtplib.SMTPException("Auth rejected")),
    )
    tools.send_email_notification("dev@fta.dev", "Dev", "Subject 3", "Body 3")
    conn = database.get_connection()
    failed = conn.execute("SELECT * FROM email_logs ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    assert "LOCAL_MAILBOX (SMTP error:" in failed["delivery_mode"]


def test_collect_terminal_metrics_and_non_windows_memory_fallback(monkeypatch):
    snap = tools.collect_terminal_metrics(error_rate_override=12.5)
    assert snap["error_rate_percent"] == 12.5
    assert 0 <= snap["cpu_percent"] <= 97.5
    assert 0 <= snap["memory_percent"] <= 100.0
    assert 0 <= snap["disk_percent"] <= 100.0

    monkeypatch.setattr(tools.os, "name", "posix")
    assert tools._get_memory_percent() == 48.0
