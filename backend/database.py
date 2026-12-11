import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional
import bcrypt

DB_PATH = os.path.join(os.path.dirname(__file__), "failure_agent.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('MANAGER', 'EMPLOYEE')),
            specialty TEXT NOT NULL DEFAULT 'Developer',
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS metrics_state (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            status TEXT NOT NULL DEFAULT 'HEALTHY',
            resolved_count INTEGER NOT NULL DEFAULT 0,
            mttr_saved_mins INTEGER NOT NULL DEFAULT 0,
            revenue_protected_inr INTEGER NOT NULL DEFAULT 0
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS jira_tickets (
            ticket_id TEXT PRIMARY KEY,
            incident_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            severity TEXT NOT NULL,
            priority TEXT NOT NULL,
            status TEXT NOT NULL,
            assignee_id INTEGER,
            assignee_name TEXT NOT NULL,
            assignee_email TEXT NOT NULL,
            sop_reference TEXT NOT NULL,
            url TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            service TEXT NOT NULL,
            error_log TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'SIMULATOR',
            matched_sop TEXT NOT NULL,
            diagnosis_json TEXT NOT NULL,
            status TEXT NOT NULL,
            action_result TEXT NOT NULL,
            github_pr TEXT,
            email_notification TEXT NOT NULL,
            jira_ticket_id TEXT,
            assigned_developer TEXT,
            terminal_snapshot_json TEXT,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS terminal_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            service TEXT NOT NULL,
            level TEXT NOT NULL,
            message TEXT NOT NULL,
            cpu_percent REAL NOT NULL,
            memory_percent REAL NOT NULL,
            incident_id TEXT
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS email_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            recipient_email TEXT NOT NULL,
            recipient_name TEXT NOT NULL,
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            delivery_mode TEXT NOT NULL,
            sent_at TEXT NOT NULL
        )
        """
    )

    # Seed metrics row if missing (starts clean at 0)
    cur.execute("SELECT COUNT(*) FROM metrics_state")
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO metrics_state (id, status, resolved_count, mttr_saved_mins, revenue_protected_inr)
            VALUES (1, 'HEALTHY', 0, 0, 0)
            """
        )

    conn.commit()
    conn.close()


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    row = conn.execute(
        "SELECT * FROM users WHERE lower(email) = lower(?)", (email.strip(),)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_count() -> int:
    conn = get_connection()
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    conn.close()
    return int(count)


def create_user(
    full_name: str,
    email: str,
    password: str,
    specialty: str = "Software Developer",
) -> Dict[str, Any]:
    """First user to sign up automatically becomes MANAGER; all subsequent users become EMPLOYEE (developer)."""
    conn = get_connection()
    now = datetime.now().isoformat(timespec="seconds")
    cur = conn.cursor()

    existing_count = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    assigned_role = "MANAGER" if existing_count == 0 else "EMPLOYEE"
    clean_specialty = (
        "Engineering Manager"
        if assigned_role == "MANAGER"
        else (specialty.strip() or "Software Developer")
    )

    cur.execute(
        """
        INSERT INTO users (full_name, email, password_hash, role, specialty, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            full_name.strip(),
            email.strip().lower(),
            hash_password(password),
            assigned_role,
            clean_specialty,
            now,
        ),
    )
    user_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return dict(row)


def list_employees() -> List[Dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT
            u.id,
            u.full_name,
            u.email,
            u.role,
            u.specialty,
            u.created_at,
            COUNT(j.ticket_id) AS assigned_tickets_count,
            SUM(CASE WHEN j.status NOT LIKE 'DONE%' THEN 1 ELSE 0 END) AS open_tickets_count
        FROM users u
        LEFT JOIN jira_tickets j ON j.assignee_id = u.id
        WHERE u.role = 'EMPLOYEE'
        GROUP BY u.id
        ORDER BY u.id ASC
        """
    ).fetchall()
    conn.close()
    result: List[Dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        item["open_tickets_count"] = int(item.get("open_tickets_count") or 0)
        item["assigned_tickets_count"] = int(item.get("assigned_tickets_count") or 0)
        result.append(item)
    return result


def get_manager_user() -> Optional[Dict[str, Any]]:
    conn = get_connection()
    row = conn.execute(
        "SELECT id, full_name, email, role, specialty, created_at FROM users WHERE role = 'MANAGER' ORDER BY id ASC LIMIT 1"
    ).fetchone()
    conn.close()
    return dict(row) if row else None
