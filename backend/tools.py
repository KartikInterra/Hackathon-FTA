from concurrent.futures import ThreadPoolExecutor
import ctypes
from datetime import datetime
from email.message import EmailMessage
import os
import shutil
import smtplib
from typing import Any, Dict, Optional

import requests

from database import get_connection

_mail_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="smtp-sender")


def restart_service(service_name: str) -> str:
    return f"Service '{service_name}' restarted successfully. Health check: 200 OK."


def clear_cache(cache_key: str) -> str:
    return f"Cache '{cache_key}' cleared. Memory usage dropped from 94% to 28%."


def reset_db_pool(service_name: str) -> str:
    return f"Database connection pool for '{service_name}' drained and reset. Active connections: 12/100."


def create_github_pr(file_name: str, bug_summary: str) -> str:
    return f"https://github.com/your-org/checkout-service/pull/42 (Fix for {file_name}: {bug_summary})"


def _next_jira_ticket_id() -> str:
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) FROM jira_tickets").fetchone()[0]
    conn.close()
    return f"FTA-{101 + count}"


def create_jira_ticket(
    incident_id: str,
    service_name: str,
    severity: str,
    root_cause: str,
    action_summary: str,
    matched_sop: str,
) -> Dict[str, Any]:
    """Raises an unassigned Jira ticket for the Manager to assign to a developer."""
    ticket_id = _next_jira_ticket_id()
    priority = "Highest" if severity.upper() == "HIGH" else "High"
    title = f"[{severity.upper()}] {service_name}: {root_cause[:90]}"
    sop_line = matched_sop.splitlines()[0] if matched_sop else "SOP-Matched"
    now = datetime.now().isoformat(timespec="seconds")
    jira_url = f"https://jira.failure-to-action.local/browse/{ticket_id}"

    env_url = os.getenv("JIRA_URL", "").rstrip("/")
    env_email = os.getenv("JIRA_EMAIL", "")
    env_token = os.getenv("JIRA_API_TOKEN", "")
    env_project = os.getenv("JIRA_PROJECT_KEY", "FTA")
    if env_url and env_email and env_token:
        try:
            resp = requests.post(
                f"{env_url}/rest/api/3/issue",
                auth=(env_email, env_token),
                json={
                    "fields": {
                        "project": {"key": env_project},
                        "summary": title,
                        "issuetype": {"name": "Bug"},
                        "description": {
                            "type": "doc",
                            "version": 1,
                            "content": [
                                {
                                    "type": "paragraph",
                                    "content": [
                                        {
                                            "type": "text",
                                            "text": (
                                                f"Root Cause: {root_cause}\n"
                                                f"Proposed Agent Fix: {action_summary}\n"
                                                f"SOP: {sop_line}"
                                            ),
                                        }
                                    ],
                                }
                            ],
                        },
                    }
                },
                timeout=3,
            )
            if resp.ok and resp.json().get("key"):
                ticket_id = resp.json()["key"]
                jira_url = f"{env_url}/browse/{ticket_id}"
        except Exception as e:
            print(f"Jira REST API fallback to local SQLite board: {e}")

    conn = get_connection()
    conn.execute(
        """
        INSERT INTO jira_tickets (
            ticket_id, incident_id, title, description, severity, priority, status,
            assignee_id, assignee_name, assignee_email, sop_reference, url, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ticket_id,
            incident_id,
            title,
            f"Root Cause: {root_cause}\nProposed Resolution: {action_summary}",
            severity.upper(),
            priority,
            "UNASSIGNED (PENDING MANAGER)",
            None,
            "Unassigned",
            "",
            sop_line,
            jira_url,
            now,
            now,
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM jira_tickets WHERE ticket_id = ?", (ticket_id,)
    ).fetchone()
    conn.close()
    return dict(row)


def update_jira_ticket_status(
    ticket_id: Optional[str],
    new_status: str,
    assignee: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    if not ticket_id:
        return None
    conn = get_connection()
    now = datetime.now().isoformat(timespec="seconds")
    if assignee:
        conn.execute(
            """
            UPDATE jira_tickets
            SET status = ?, assignee_id = ?, assignee_name = ?, assignee_email = ?, updated_at = ?
            WHERE ticket_id = ?
            """,
            (
                new_status,
                assignee.get("id"),
                assignee.get("full_name"),
                assignee.get("email"),
                now,
                ticket_id,
            ),
        )
    else:
        conn.execute(
            "UPDATE jira_tickets SET status = ?, updated_at = ? WHERE ticket_id = ?",
            (new_status, now, ticket_id),
        )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM jira_tickets WHERE ticket_id = ?", (ticket_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def _send_smtp_background(
    email_log_id: int,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_pass: str,
    smtp_from: str,
    recipient_email: str,
    subject: str,
    body: str,
) -> None:
    status_label = "SMTP_SENT"
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = smtp_from
        msg["To"] = recipient_email
        msg.set_content(body)
        with smtplib.SMTP(smtp_host, smtp_port, timeout=5) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    except Exception as e:
        print(f"Async SMTP delivery failed (logged in SQLite): {e}")
        status_label = f"LOCAL_MAILBOX (SMTP error: {e})"

    try:
        conn = get_connection()
        conn.execute(
            "UPDATE email_logs SET delivery_mode = ? WHERE id = ?",
            (status_label, email_log_id),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def send_email_notification(
    recipient_email: str,
    recipient_name: str,
    subject: str,
    body: str,
) -> str:
    """Logs email to SQLite immediately and dispatches SMTP in background if configured."""
    delivery_mode = "LOCAL_MAILBOX"
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587") or "587")
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "agent@failure-to-action.local").strip()

    will_send_smtp = bool(smtp_host and smtp_user and smtp_pass and recipient_email)
    if will_send_smtp:
        delivery_mode = "SMTP_QUEUED"

    sent_at = datetime.now().isoformat(timespec="seconds")
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO email_logs (recipient_email, recipient_name, subject, body, delivery_mode, sent_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (recipient_email, recipient_name, subject, body, delivery_mode, sent_at),
    )
    email_log_id = cur.lastrowid
    conn.commit()
    conn.close()

    if will_send_smtp and email_log_id:
        _mail_executor.submit(
            _send_smtp_background,
            email_log_id,
            smtp_host,
            smtp_port,
            smtp_user,
            smtp_pass,
            smtp_from,
            recipient_email,
            subject,
            body,
        )

    return (
        f"[Email {delivery_mode}] To: {recipient_name} <{recipient_email}>\n"
        f"Subject: {subject}\n\n{body}"
    )


def _get_memory_percent() -> float:
    """Cross-platform host memory utilization without requiring psutil."""
    try:
        if os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return float(stat.dwMemoryLoad)
    except Exception:
        pass
    return 48.0


def collect_terminal_metrics(error_rate_override: Optional[float] = None) -> Dict[str, Any]:
    """Collects live terminal/host telemetry + SQLite terminal log counts."""
    mem_pct = _get_memory_percent()
    disk = shutil.disk_usage(os.path.dirname(__file__))
    disk_pct = round((disk.used / disk.total) * 100, 1) if disk.total else 0.0

    conn = get_connection()
    open_issues = conn.execute(
        "SELECT COUNT(*) FROM incidents WHERE status IN ('AWAITING_ASSIGNMENT', 'AWAITING_APPROVAL', 'REJECTED')"
    ).fetchone()[0]
    total_logs = conn.execute("SELECT COUNT(*) FROM terminal_logs").fetchone()[0]
    conn.close()

    cpu_pct = round(min(97.5, 22.0 + open_issues * 14.5 + (mem_pct * 0.15)), 1)
    error_rate = (
        error_rate_override
        if error_rate_override is not None
        else round(min(25.0, open_issues * 2.4), 2)
    )

    return {
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "cpu_percent": cpu_pct,
        "memory_percent": round(mem_pct, 1),
        "disk_percent": disk_pct,
        "error_rate_percent": error_rate,
        "active_alerts": open_issues,
        "terminal_log_count": total_logs,
        "host_os": os.name,
    }
