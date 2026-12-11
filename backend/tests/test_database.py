import sqlite3
import pytest
import database


def test_get_connection_uses_row_factory():
    conn = database.get_connection()
    try:
        assert isinstance(conn, sqlite3.Connection)
        assert conn.row_factory is sqlite3.Row
    finally:
        conn.close()


def test_init_db_creates_all_tables_and_is_idempotent():
    database.init_db()  # Second call on already initialized DB
    conn = database.get_connection()
    try:
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        expected = {
            "users",
            "metrics_state",
            "jira_tickets",
            "incidents",
            "terminal_logs",
            "email_logs",
        }
        assert expected.issubset(tables)

        metrics = conn.execute("SELECT * FROM metrics_state WHERE id = 1").fetchone()
        assert dict(metrics) == {
            "id": 1,
            "status": "HEALTHY",
            "resolved_count": 0,
            "mttr_saved_mins": 0,
            "revenue_protected_inr": 0,
        }
    finally:
        conn.close()


def test_hash_and_verify_password_normal_and_edge_cases():
    hashed = database.hash_password("My$ecret123!")
    assert hashed != "My$ecret123!"
    assert database.verify_password("My$ecret123!", hashed) is True
    assert database.verify_password("wrong-password", hashed) is False
    assert database.verify_password("", hashed) is False


def test_verify_password_handles_malformed_or_none_inputs():
    assert database.verify_password("pass", "not-a-valid-bcrypt-hash") is False
    assert database.verify_password("pass", "") is False
    assert database.verify_password(None, "hash") is False  # type: ignore[arg-type]
    assert database.verify_password("pass", None) is False  # type: ignore[arg-type]


def test_first_user_becomes_manager_and_subsequent_become_employees():
    assert database.get_user_count() == 0
    assert database.get_manager_user() is None

    first = database.create_user("  Alice Manager ", " ALICE@FTA.DEV ", "pass1234", "Backend")
    assert first["role"] == "MANAGER"
    assert first["email"] == "alice@fta.dev"
    assert first["full_name"] == "Alice Manager"
    assert first["specialty"] == "Engineering Manager"

    second = database.create_user("Bob Dev", "bob@fta.dev", "pass1234", "   ")
    assert second["role"] == "EMPLOYEE"
    assert second["specialty"] == "Software Developer"

    third = database.create_user("Charlie Dev", "charlie@fta.dev", "pass1234", "Database")
    assert third["role"] == "EMPLOYEE"
    assert third["specialty"] == "Database"
    assert database.get_user_count() == 3


def test_create_user_duplicate_email_raises_integrity_error():
    database.create_user("Alice", "dup@fta.dev", "pass1234")
    with pytest.raises(sqlite3.IntegrityError):
        database.create_user("Alice 2", "DUP@FTA.DEV", "pass1234")


def test_user_lookup_helpers_and_missing_records():
    u = database.create_user("Alice", "alice@fta.dev", "pass1234")
    assert database.get_user_by_email("  ALICE@fta.dev ")["id"] == u["id"]
    assert database.get_user_by_id(u["id"])["email"] == "alice@fta.dev"
    assert database.get_user_by_email("missing@fta.dev") is None
    assert database.get_user_by_id(9999) is None
    assert database.get_manager_user()["id"] == u["id"]


def test_list_employees_excludes_manager_and_aggregates_ticket_counts():
    database.create_user("Alice Mgr", "mgr@fta.dev", "pass1234")
    emp1 = database.create_user("Bob", "bob@fta.dev", "pass1234")
    emp2 = database.create_user("Charlie", "charlie@fta.dev", "pass1234")

    conn = database.get_connection()
    conn.executemany(
        """
        INSERT INTO jira_tickets (
            ticket_id, incident_id, title, description, severity, priority, status,
            assignee_id, assignee_name, assignee_email, sop_reference, url, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("FTA-101", "inc1", "t1", "d1", "MEDIUM", "High", "ASSIGNED", emp1["id"], "Bob", "bob@fta.dev", "SOP", "http://x", "2026", "2026"),
            ("FTA-102", "inc2", "t2", "d2", "HIGH", "Highest", "DONE (AGENT RESOLVED)", emp1["id"], "Bob", "bob@fta.dev", "SOP", "http://x", "2026", "2026"),
        ],
    )
    conn.commit()
    conn.close()

    employees = database.list_employees()
    assert len(employees) == 2
    assert all(e["role"] == "EMPLOYEE" for e in employees)

    by_id = {e["id"]: e for e in employees}
    assert by_id[emp1["id"]]["assigned_tickets_count"] == 2
    assert by_id[emp1["id"]]["open_tickets_count"] == 1
    assert by_id[emp2["id"]]["assigned_tickets_count"] == 0
    assert by_id[emp2["id"]]["open_tickets_count"] == 0
