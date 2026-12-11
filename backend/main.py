import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from auth import create_access_token, get_current_user, require_manager, serialize_user
from database import (
    create_user,
    get_connection,
    get_manager_user,
    get_user_by_email,
    get_user_by_id,
    get_user_count,
    init_db,
    list_employees,
    verify_password,
)
from rag_engine import (
    add_new_learning_async,
    get_recent_chroma_logs,
    log_incident_to_chroma_async,
    retrieve_sop,
    seed_initial_sops,
)
from tools import (
    clear_cache,
    collect_terminal_metrics,
    create_github_pr,
    create_jira_ticket,
    reset_db_pool,
    restart_service,
    send_email_notification,
    update_jira_ticket_status,
)

load_dotenv()

app = FastAPI(title="Failure-to-Action AI Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

llm = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",
    google_api_key=os.getenv("GEMINI_API_KEY"),
    max_output_tokens=220,
    max_retries=1,
    timeout=6.0,
    thinking_budget=0,
    response_mime_type="application/json",
)

_diagnosis_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "SRE AI Agent. Using ONLY the SOP, return JSON with keys: "
            "root_cause, risk_level (LOW|MEDIUM|HIGH), blast_radius, "
            "recommended_tool (clear_cache|restart_service|reset_db_pool|create_github_pr), action_summary.",
        ),
        (
            "human",
            "Service: {service}\nError: {log}\nCPU={cpu}% Mem={mem}%\nSOP:\n{sop}",
        ),
    ]
)
_diagnosis_chain = _diagnosis_prompt | llm
_diagnosis_cache: Dict[str, Dict[str, Any]] = {}


@app.on_event("startup")
def startup_event() -> None:
    init_db()
    seed_initial_sops()


# -------------------- Pydantic Schemas --------------------

class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    specialty: str = "Software Developer"


class LoginRequest(BaseModel):
    email: str
    password: str


class SimulateRequest(BaseModel):
    scenario: str


class TerminalIngestRequest(BaseModel):
    service: str = "backend-api"
    log_line: str
    level: str = "ERROR"


class ApprovalRequest(BaseModel):
    approved: bool
    save_to_kb: bool = True


class ManualResolveRequest(BaseModel):
    resolution_notes: str = "Resolved manually by assigned developer."


class AssignTicketRequest(BaseModel):
    employee_id: int


SCENARIO_LOGS: Dict[str, Dict[str, str]] = {
    "CACHE_OVERFLOW": {
        "service": "api-gateway-cache",
        "log": "CRITICAL: Redis cache memory at 95%. CacheOverflowException on /api/v1/products.",
    },
    "SERVER_HANG": {
        "service": "catalog-worker",
        "log": "WARN: catalog-worker health check failed (HTTP 502). Process restart required.",
    },
    "PAYMENT_TIMEOUT": {
        "service": "payment-worker",
        "log": "ERROR: HTTP 504 Gateway Timeout on /api/payment. Connection pool exhausted.",
    },
    "DATABASE_TIMEOUT": {
        "service": "orders-postgres-db",
        "log": "ERROR: DBQueryTimeoutException on PostgreSQL primary. Remaining connection slots reserved.",
    },
    "CHECKOUT_CODE_BUG": {
        "service": "checkout-service",
        "log": "FATAL: NullPointerException in checkout_service.py line 142 while calculating discount.",
    },
}


# -------------------- SQLite Helpers --------------------

def _get_metrics_dict() -> Dict[str, Any]:
    conn = get_connection()
    row = conn.execute("SELECT * FROM metrics_state WHERE id = 1").fetchone()
    conn.close()
    return dict(row) if row else {
        "status": "HEALTHY",
        "resolved_count": 0,
        "mttr_saved_mins": 0,
        "revenue_protected_inr": 0,
    }


def _recompute_system_status() -> str:
    conn = get_connection()
    rows = conn.execute(
        "SELECT diagnosis_json, status FROM incidents WHERE status IN ('AWAITING_ASSIGNMENT', 'AWAITING_APPROVAL')"
    ).fetchall()
    new_status = "HEALTHY"
    for r in rows:
        diag = json.loads(r["diagnosis_json"])
        if str(diag.get("risk_level", "")).upper() == "HIGH":
            new_status = "CRITICAL ALERT"
            break
        new_status = "ELEVATED ALERT"

    conn.execute("UPDATE metrics_state SET status = ? WHERE id = 1", (new_status,))
    conn.commit()
    conn.close()
    return new_status


def _increment_metrics(mttr_delta: int, revenue_delta: int) -> None:
    conn = get_connection()
    conn.execute(
        """
        UPDATE metrics_state
        SET resolved_count = resolved_count + 1,
            mttr_saved_mins = mttr_saved_mins + ?,
            revenue_protected_inr = revenue_protected_inr + ?
        WHERE id = 1
        """,
        (mttr_delta, revenue_delta),
    )
    conn.commit()
    conn.close()


def _hydrate_incident(row: Any, tickets_by_id: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    data = dict(row)
    diagnosis = json.loads(data.pop("diagnosis_json"))
    terminal_raw = data.pop("terminal_snapshot_json", None)
    terminal_snapshot = json.loads(terminal_raw) if terminal_raw else None

    jira_ticket = None
    ticket_id = data.get("jira_ticket_id")
    if ticket_id:
        if tickets_by_id is not None:
            jira_ticket = tickets_by_id.get(ticket_id)
        else:
            conn = get_connection()
            t_row = conn.execute(
                "SELECT * FROM jira_tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
            conn.close()
            if t_row:
                jira_ticket = dict(t_row)

    return {
        "id": data["id"],
        "timestamp": data["timestamp"],
        "service": data["service"],
        "error_log": data["error_log"],
        "source": data["source"],
        "matched_sop": data["matched_sop"],
        "diagnosis": diagnosis,
        "status": data["status"],
        "action_result": data["action_result"],
        "github_pr": data["github_pr"],
        "email_notification": data["email_notification"],
        "jira_ticket": jira_ticket,
        "assigned_developer": data["assigned_developer"],
        "terminal_snapshot": terminal_snapshot,
    }


def _build_dashboard_payload(user: Dict[str, Any]) -> Dict[str, Any]:
    """Builds full role-scoped dashboard state in one SQLite pass + non-blocking Chroma read."""
    conn = get_connection()
    m_row = conn.execute("SELECT * FROM metrics_state WHERE id = 1").fetchone()
    metrics = dict(m_row) if m_row else {
        "status": "HEALTHY",
        "resolved_count": 0,
        "mttr_saved_mins": 0,
        "revenue_protected_inr": 0,
    }

    if user["role"] == "MANAGER":
        ticket_rows = conn.execute(
            "SELECT * FROM jira_tickets ORDER BY created_at DESC"
        ).fetchall()
        inc_rows = conn.execute(
            "SELECT * FROM incidents ORDER BY created_at DESC"
        ).fetchall()
        email_rows = conn.execute(
            "SELECT * FROM email_logs ORDER BY id DESC LIMIT 30"
        ).fetchall()
    else:
        ticket_rows = conn.execute(
            "SELECT * FROM jira_tickets WHERE assignee_id = ? ORDER BY created_at DESC",
            (user["id"],),
        ).fetchall()
        inc_rows = conn.execute(
            """
            SELECT i.*
            FROM incidents i
            INNER JOIN jira_tickets j ON i.jira_ticket_id = j.ticket_id
            WHERE j.assignee_id = ?
            ORDER BY i.created_at DESC
            """,
            (user["id"],),
        ).fetchall()
        email_rows = conn.execute(
            "SELECT * FROM email_logs WHERE lower(recipient_email) = lower(?) ORDER BY id DESC LIMIT 30",
            (user["email"],),
        ).fetchall()

    jira_tickets = [dict(r) for r in ticket_rows]
    tickets_by_id = {t["ticket_id"]: t for t in jira_tickets}
    incidents = [_hydrate_incident(r, tickets_by_id=tickets_by_id) for r in inc_rows]
    emails = [dict(r) for r in email_rows]
    conn.close()

    employees = list_employees() if user["role"] == "MANAGER" else []
    terminal_snapshot = collect_terminal_metrics()
    chroma_logs = get_recent_chroma_logs(limit=20, wait_for_pending=False)

    return {
        "metrics": metrics,
        "incidents": incidents,
        "jira_tickets": jira_tickets,
        "emails": emails,
        "employees": employees,
        "terminal_snapshot": terminal_snapshot,
        "chroma_logs": chroma_logs,
    }


def _save_incident_record(record: Dict[str, Any]) -> None:
    conn = get_connection()
    jira_id = record["jira_ticket"]["ticket_id"] if record.get("jira_ticket") else None
    conn.execute(
        """
        INSERT OR REPLACE INTO incidents (
            id, timestamp, service, error_log, source, matched_sop, diagnosis_json,
            status, action_result, github_pr, email_notification, jira_ticket_id,
            assigned_developer, terminal_snapshot_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record["id"],
            record["timestamp"],
            record["service"],
            record["error_log"],
            record.get("source", "SIMULATOR"),
            record["matched_sop"],
            json.dumps(record["diagnosis"]),
            record["status"],
            record["action_result"],
            record.get("github_pr"),
            record["email_notification"],
            jira_id,
            record.get("assigned_developer"),
            json.dumps(record.get("terminal_snapshot")),
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
    conn.commit()
    conn.close()


def _log_terminal_line(
    service: str,
    level: str,
    message: str,
    terminal_snapshot: Dict[str, Any],
    incident_id: Optional[str] = None,
) -> None:
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO terminal_logs (timestamp, service, level, message, cpu_percent, memory_percent, incident_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            datetime.now().strftime("%H:%M:%S"),
            service,
            level.upper(),
            message,
            terminal_snapshot.get("cpu_percent", 0.0),
            terminal_snapshot.get("memory_percent", 0.0),
            incident_id,
        ),
    )
    conn.commit()
    conn.close()


# -------------------- Core Agent Pipeline --------------------

def _fallback_diagnosis(service_name: str, error_log: str) -> Dict[str, Any]:
    upper = f"{service_name} {error_log}".upper()
    if "CACHE" in upper or "REDIS" in upper:
        return {
            "root_cause": "Redis cache memory threshold exceeded (95%).",
            "risk_level": "LOW",
            "blast_radius": "~40 users/min experiencing slow catalog load (~₹5,000/min impact)",
            "recommended_tool": "clear_cache",
            "action_summary": "Clear non-essential Redis cache keys automatically.",
        }
    if "502" in upper or "RESTART" in upper or "HANG" in upper or "UNRESPONSIVE" in upper:
        return {
            "root_cause": "Worker process unresponsive; health check returning 502.",
            "risk_level": "LOW",
            "blast_radius": "~25 users/min experiencing delayed worker responses (~₹4,000/min impact)",
            "recommended_tool": "restart_service",
            "action_summary": f"Automatically restart {service_name} worker and verify 200 OK.",
        }
    if "DATABASE" in upper or "POSTGRES" in upper or "SQL" in upper or "DB" in upper or "SLOT" in upper:
        return {
            "root_cause": "PostgreSQL connection pool saturated causing query timeouts.",
            "risk_level": "MEDIUM",
            "blast_radius": "~150 users/min encountering order read/write timeouts (~₹60,000/min impact)",
            "recommended_tool": "reset_db_pool",
            "action_summary": f"Drain and reset database connection pool for {service_name}.",
        }
    if "504" in upper or "PAYMENT" in upper:
        return {
            "root_cause": "Payment gateway connection pool exhausted causing 504 timeouts.",
            "risk_level": "MEDIUM",
            "blast_radius": "~120 users/min affected at payment step (~₹45,000/min revenue impact)",
            "recommended_tool": "restart_service",
            "action_summary": f"Restart {service_name} connection pool and verify payment health.",
        }
    return {
        "root_cause": "Unhandled NullPointerException in checkout_service.py line 142.",
        "risk_level": "HIGH",
        "blast_radius": "~300 users/min blocked at checkout (~₹1,20,000/min revenue impact)",
        "recommended_tool": "create_github_pr",
        "action_summary": "Apply null-check patch via GitHub PR #42 and redeploy checkout-service.",
    }


def run_agent_pipeline(
    service_name: str, error_log: str, source: str = "SIMULATOR"
) -> Dict[str, Any]:
    terminal_snapshot = collect_terminal_metrics(error_rate_override=8.4)
    matched_sop = retrieve_sop(error_log)
    cache_key = f"{service_name}||{error_log}||{matched_sop}"

    cached = _diagnosis_cache.get(cache_key)
    if cached is not None:
        diagnosis = dict(cached)
    else:
        try:
            response = _diagnosis_chain.invoke(
                {
                    "service": service_name,
                    "log": error_log,
                    "cpu": terminal_snapshot["cpu_percent"],
                    "mem": terminal_snapshot["memory_percent"],
                    "sop": matched_sop,
                }
            )
            if isinstance(response.content, list):
                content_str = "".join(
                    block.get("text", "") if isinstance(block, dict) else str(block)
                    for block in response.content
                )
            else:
                content_str = str(response.content)

            raw_text = content_str.strip().replace("```json", "").replace("```", "").strip()
            diagnosis = json.loads(raw_text)
            if len(_diagnosis_cache) >= 128:
                _diagnosis_cache.clear()
            _diagnosis_cache[cache_key] = dict(diagnosis)
        except Exception as e:
            print(f"LLM / Pipeline Error (using fallback): {e}")
            diagnosis = _fallback_diagnosis(service_name, error_log)

    incident_id = str(uuid.uuid4())[:8]
    risk = str(diagnosis.get("risk_level", "MEDIUM")).upper()
    if risk not in ("LOW", "MEDIUM", "HIGH"):
        risk = "MEDIUM"
    diagnosis["risk_level"] = risk
    tool_name = diagnosis.get("recommended_tool", "restart_service")

    action_result = ""
    github_pr: Optional[str] = None
    jira_ticket: Optional[Dict[str, Any]] = None
    assigned_developer: Optional[str] = None
    email_msg = ""
    status = "RESOLVED"

    manager = get_manager_user()
    mgr_email = manager["email"] if manager else "manager@fta.local"
    mgr_name = manager["full_name"] if manager else "Engineering Manager"

    # LOW -> Auto-resolved directly by the agent
    # MEDIUM & HIGH -> Check SOP, raise Jira ticket (Unassigned), Manager assigns developer, Email sent to developer
    if risk == "LOW":
        if tool_name == "clear_cache":
            action_result = clear_cache(service_name)
        else:
            action_result = restart_service(service_name)

        email_msg = send_email_notification(
            recipient_email=mgr_email,
            recipient_name=mgr_name,
            subject=f"[LOW RISK Auto-Resolved] {service_name} (#{incident_id})",
            body=(
                f"Service: {service_name}\n"
                f"Error: {error_log}\n"
                f"Root Cause: {diagnosis['root_cause']}\n"
                f"Agent Resolution: {action_result}"
            ),
        )
        _increment_metrics(mttr_delta=20, revenue_delta=15000)
    else:
        status = "AWAITING_ASSIGNMENT"
        jira_ticket = create_jira_ticket(
            incident_id=incident_id,
            service_name=service_name,
            severity=risk,
            root_cause=diagnosis["root_cause"],
            action_summary=diagnosis["action_summary"],
            matched_sop=matched_sop,
        )

        if risk == "HIGH" or tool_name == "create_github_pr":
            github_pr = create_github_pr("checkout_service.py", diagnosis["root_cause"])
            action_result = (
                f"Jira {jira_ticket['ticket_id']} raised and GitHub PR opened. "
                f"Waiting for Manager to assign a developer."
            )
        else:
            action_result = (
                f"Jira {jira_ticket['ticket_id']} raised from SOP match. "
                f"Waiting for Manager to assign a developer."
            )

        email_msg = send_email_notification(
            recipient_email=mgr_email,
            recipient_name=mgr_name,
            subject=f"[Action Needed] Jira {jira_ticket['ticket_id']} Raised ({risk} Risk) - Assign Developer",
            body=(
                f"Hello {mgr_name},\n\n"
                f"Jira Ticket Raised: {jira_ticket['ticket_id']}\n"
                f"Service: {service_name}\n"
                f"Error: {error_log}\n"
                f"Root Cause: {diagnosis['root_cause']}\n"
                f"Blast Radius: {diagnosis['blast_radius']}\n"
                f"Proposed Agent Fix: {diagnosis['action_summary']}\n\n"
                f"Please assign a developer in the Manager Dashboard."
            ),
        )

    _log_terminal_line(
        service=service_name,
        level="CRITICAL" if risk == "HIGH" else ("ERROR" if risk == "MEDIUM" else "WARN"),
        message=error_log,
        terminal_snapshot=terminal_snapshot,
        incident_id=incident_id,
    )

    incident_record: Dict[str, Any] = {
        "id": incident_id,
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        "service": service_name,
        "error_log": error_log,
        "source": source,
        "matched_sop": matched_sop,
        "diagnosis": diagnosis,
        "status": status,
        "action_result": action_result,
        "github_pr": github_pr,
        "email_notification": email_msg,
        "jira_ticket": jira_ticket,
        "assigned_developer": assigned_developer,
        "terminal_snapshot": terminal_snapshot,
    }

    _save_incident_record(incident_record)
    _recompute_system_status()

    log_incident_to_chroma_async(
        incident_id=incident_id,
        service=service_name,
        error_log=error_log,
        risk_level=risk,
        status=status,
        root_cause=diagnosis["root_cause"],
        action_summary=diagnosis["action_summary"],
        jira_ticket_id=jira_ticket["ticket_id"] if jira_ticket else None,
        terminal_cpu=terminal_snapshot["cpu_percent"],
        terminal_mem=terminal_snapshot["memory_percent"],
    )
    return incident_record


# -------------------- Auth Endpoints --------------------

@app.get("/api/auth/bootstrap-status")
def bootstrap_status():
    return {"is_first_user": get_user_count() == 0}


@app.post("/api/auth/signup")
def signup(req: SignupRequest):
    if not req.full_name.strip() or not req.email.strip() or len(req.password) < 4:
        raise HTTPException(
            status_code=400,
            detail="Full name, valid email, and password (min 4 characters) are required.",
        )
    if get_user_by_email(req.email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = create_user(
        full_name=req.full_name,
        email=req.email,
        password=req.password,
        specialty=req.specialty,
    )
    token = create_access_token(user)
    user_data = serialize_user(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_data,
        "dashboard": _build_dashboard_payload(user_data),
    }


@app.post("/api/auth/login")
def login(req: LoginRequest):
    user = get_user_by_email(req.email)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token(user)
    user_data = serialize_user(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user_data,
        "dashboard": _build_dashboard_payload(user_data),
    }


@app.get("/api/dashboard")
def get_dashboard(current_user: Dict[str, Any] = Depends(get_current_user)):
    return _build_dashboard_payload(current_user)


@app.get("/api/auth/me")
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)):
    return current_user


@app.get("/api/users/employees")
def get_employees(manager: Dict[str, Any] = Depends(require_manager)):
    return list_employees()


# -------------------- Incident, Jira & Terminal Endpoints --------------------

@app.post("/api/simulate-failure")
def simulate_failure(
    req: SimulateRequest, manager: Dict[str, Any] = Depends(require_manager)
):
    data = SCENARIO_LOGS.get(req.scenario)
    if not data:
        raise HTTPException(status_code=400, detail="Invalid scenario")
    return run_agent_pipeline(data["service"], data["log"], source="SIMULATOR")


@app.post("/api/terminal/ingest")
def ingest_terminal_log(
    req: TerminalIngestRequest, manager: Dict[str, Any] = Depends(require_manager)
):
    if not req.log_line.strip():
        raise HTTPException(status_code=400, detail="Terminal log line cannot be empty.")
    return run_agent_pipeline(
        req.service.strip() or "terminal-app",
        req.log_line.strip(),
        source="TERMINAL",
    )


@app.get("/api/terminal/metrics")
def get_terminal_metrics(current_user: Dict[str, Any] = Depends(get_current_user)):
    snapshot = collect_terminal_metrics()
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM terminal_logs ORDER BY id DESC LIMIT 20"
    ).fetchall()
    conn.close()
    return {
        "snapshot": snapshot,
        "logs": [dict(r) for r in rows],
    }


@app.get("/api/chroma/logs")
def get_chroma_logs(current_user: Dict[str, Any] = Depends(get_current_user)):
    return get_recent_chroma_logs(limit=20)


@app.get("/api/emails")
def get_email_logs(current_user: Dict[str, Any] = Depends(get_current_user)):
    conn = get_connection()
    if current_user["role"] == "MANAGER":
        rows = conn.execute(
            "SELECT * FROM email_logs ORDER BY id DESC LIMIT 30"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM email_logs WHERE lower(recipient_email) = lower(?) ORDER BY id DESC LIMIT 30",
            (current_user["email"],),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/webhooks/alertmanager")
def alertmanager_webhook(payload: Dict[str, Any]):
    """Prometheus Alertmanager Webhook receiver."""
    alerts = payload.get("alerts", [])
    if not alerts:
        return {"message": "No alerts in payload"}
    first_alert = alerts[0]
    service = first_alert.get("labels", {}).get("service", "unknown-service")
    summary = first_alert.get("annotations", {}).get("summary", "Alert triggered from Prometheus")
    return run_agent_pipeline(service, summary, source="ALERTMANAGER")


@app.post("/api/jira-tickets/{ticket_id}/assign")
def assign_jira_ticket(
    ticket_id: str,
    req: AssignTicketRequest,
    manager: Dict[str, Any] = Depends(require_manager),
):
    emp = get_user_by_id(req.employee_id)
    if not emp or emp["role"] != "EMPLOYEE":
        raise HTTPException(status_code=404, detail="Developer account not found.")

    conn = get_connection()
    t_row = conn.execute(
        "SELECT * FROM jira_tickets WHERE ticket_id = ?", (ticket_id,)
    ).fetchone()
    if not t_row:
        conn.close()
        raise HTTPException(status_code=404, detail="Jira ticket not found.")

    inc_row = conn.execute(
        "SELECT * FROM incidents WHERE jira_ticket_id = ?", (ticket_id,)
    ).fetchone()
    conn.close()

    updated_ticket = update_jira_ticket_status(
        ticket_id, "ASSIGNED (AWAITING DEVELOPER)", assignee=emp
    )

    if not inc_row:
        return {"ticket": updated_ticket}

    inc = _hydrate_incident(inc_row)
    diagnosis = inc["diagnosis"]
    risk = str(diagnosis.get("risk_level", "MEDIUM")).upper()
    pr_line = f"\nGitHub PR: {inc['github_pr']}" if inc.get("github_pr") else ""

    inc["assigned_developer"] = emp["full_name"]
    inc["jira_ticket"] = updated_ticket
    inc["status"] = "AWAITING_APPROVAL"
    inc["action_result"] = (
        f"Manager {manager['full_name']} assigned Jira {ticket_id} to {emp['full_name']}. "
        f"Email sent to {emp['email']} awaiting Approve (Agent Fix) or Reject (Manual Fix)."
    )
    inc["email_notification"] = send_email_notification(
        recipient_email=emp["email"],
        recipient_name=emp["full_name"],
        subject=f"[Jira {ticket_id}] Assigned to You ({risk} Risk): {inc['service']}",
        body=(
            f"Hello {emp['full_name']},\n\n"
            f"You have been assigned Jira Ticket {ticket_id} by Manager {manager['full_name']}.\n\n"
            f"--- Error Details ---\n"
            f"Service: {inc['service']}\n"
            f"Severity: {risk} RISK\n"
            f"Error Log: {inc['error_log']}\n"
            f"Root Cause: {diagnosis['root_cause']}\n"
            f"Blast Radius: {diagnosis['blast_radius']}\n\n"
            f"--- How the Agent Proposes to Resolve It ---\n"
            f"Recommended Tool: {diagnosis['recommended_tool']}\n"
            f"Resolution Plan: {diagnosis['action_summary']}{pr_line}\n\n"
            f"Please log into your Developer Dashboard to Approve (LLM Agent resolves automatically) "
            f"or Reject (solve it yourself manually)."
        ),
    )

    _save_incident_record(inc)
    _recompute_system_status()
    log_incident_to_chroma_async(
        incident_id=inc["id"],
        service=inc["service"],
        error_log=inc["error_log"],
        risk_level=risk,
        status=inc["status"],
        root_cause=diagnosis["root_cause"],
        action_summary=f"Assigned Jira {ticket_id} to {emp['full_name']}: {diagnosis['action_summary']}",
        jira_ticket_id=ticket_id,
        terminal_cpu=(inc.get("terminal_snapshot") or {}).get("cpu_percent"),
        terminal_mem=(inc.get("terminal_snapshot") or {}).get("memory_percent"),
    )
    return inc


def _authorize_incident_actor(inc: Dict[str, Any], current_user: Dict[str, Any]) -> None:
    if current_user["role"] == "MANAGER":
        return
    ticket = inc.get("jira_ticket")
    if not ticket or ticket.get("assignee_id") != current_user["id"]:
        raise HTTPException(
            status_code=403,
            detail="You can only act on Jira tickets assigned to you.",
        )


@app.post("/api/approve-action/{incident_id}")
def approve_action(
    incident_id: str,
    req: ApprovalRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    conn = get_connection()
    row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Incident not found")

    inc = _hydrate_incident(row)
    _authorize_incident_actor(inc, current_user)

    if inc["status"] == "AWAITING_ASSIGNMENT":
        raise HTTPException(
            status_code=400,
            detail="Manager must assign a developer to the Jira ticket first.",
        )

    diagnosis = inc["diagnosis"]
    risk = str(diagnosis.get("risk_level", "MEDIUM")).upper()
    tool_name = diagnosis.get("recommended_tool", "restart_service")
    jira_id = inc["jira_ticket"]["ticket_id"] if inc.get("jira_ticket") else "N/A"
    actor_name = current_user["full_name"]
    recipient_email = (
        inc["jira_ticket"]["assignee_email"]
        if inc.get("jira_ticket") and inc["jira_ticket"].get("assignee_email")
        else current_user["email"]
    )
    recipient_name = (
        inc["jira_ticket"]["assignee_name"]
        if inc.get("jira_ticket") and inc["jira_ticket"].get("assignee_name")
        else actor_name
    )

    if req.approved:
        if tool_name == "clear_cache":
            tool_out = clear_cache(inc["service"])
        elif tool_name == "reset_db_pool":
            tool_out = reset_db_pool(inc["service"])
        elif tool_name == "create_github_pr" or risk == "HIGH":
            tool_out = "GitHub PR #42 merged and deployed successfully."
        else:
            tool_out = restart_service(inc["service"])

        inc["status"] = "RESOLVED"
        inc["action_result"] = f"Approved by {actor_name}! LLM Agent resolved the issue: {tool_out}"
        if inc.get("jira_ticket"):
            inc["jira_ticket"] = update_jira_ticket_status(
                inc["jira_ticket"]["ticket_id"], "DONE (AGENT RESOLVED)"
            )
        inc["email_notification"] = send_email_notification(
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject=f"[Jira {jira_id}] Resolved by AI Agent ({inc['service']})",
            body=(
                f"Hello {recipient_name},\n\n"
                f"Approved by: {actor_name}\n"
                f"Jira Ticket {jira_id} has been resolved automatically by the LLM Agent.\n"
                f"Execution Result: {tool_out}"
            ),
        )
        _increment_metrics(
            mttr_delta=60 if risk == "HIGH" else 35,
            revenue_delta=120000 if risk == "HIGH" else 50000,
        )
        if req.save_to_kb:
            add_new_learning_async(
                f"SOP-Learned-{incident_id}",
                inc["error_log"],
                diagnosis["action_summary"],
            )
    else:
        inc["status"] = "REJECTED"
        dev_name = inc.get("assigned_developer") or actor_name
        inc["action_result"] = (
            f"Auto-fix rejected by {actor_name}. Jira {jira_id} is marked for manual resolution by {dev_name}."
        )
        if inc.get("jira_ticket"):
            inc["jira_ticket"] = update_jira_ticket_status(
                inc["jira_ticket"]["ticket_id"], "IN_PROGRESS (MANUAL FIX)"
            )
        inc["email_notification"] = send_email_notification(
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject=f"[Jira {jira_id}] Manual Fix Selected by {actor_name}",
            body=(
                f"Hello {recipient_name},\n\n"
                f"LLM Agent auto-resolution was rejected by {actor_name}.\n"
                f"Jira Ticket {jira_id} remains assigned to {dev_name} for manual resolution."
            ),
        )

    _save_incident_record(inc)
    _recompute_system_status()
    log_incident_to_chroma_async(
        incident_id=inc["id"],
        service=inc["service"],
        error_log=inc["error_log"],
        risk_level=risk,
        status=inc["status"],
        root_cause=diagnosis["root_cause"],
        action_summary=inc["action_result"],
        jira_ticket_id=jira_id if jira_id != "N/A" else None,
        terminal_cpu=(inc.get("terminal_snapshot") or {}).get("cpu_percent"),
        terminal_mem=(inc.get("terminal_snapshot") or {}).get("memory_percent"),
    )
    return inc


@app.post("/api/manual-resolve/{incident_id}")
def manual_resolve(
    incident_id: str,
    req: ManualResolveRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    conn = get_connection()
    row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Incident not found")

    inc = _hydrate_incident(row)
    _authorize_incident_actor(inc, current_user)

    diagnosis = inc["diagnosis"]
    risk = str(diagnosis.get("risk_level", "MEDIUM")).upper()
    jira_id = inc["jira_ticket"]["ticket_id"] if inc.get("jira_ticket") else "N/A"
    manager = get_manager_user()
    mgr_email = manager["email"] if manager else current_user["email"]
    mgr_name = manager["full_name"] if manager else current_user["full_name"]

    inc["status"] = "RESOLVED"
    inc["action_result"] = (
        f"Manually resolved by {current_user['full_name']}: {req.resolution_notes}"
    )
    if inc.get("jira_ticket"):
        inc["jira_ticket"] = update_jira_ticket_status(
            inc["jira_ticket"]["ticket_id"], "DONE (MANUAL FIX)"
        )
    inc["email_notification"] = send_email_notification(
        recipient_email=mgr_email,
        recipient_name=mgr_name,
        subject=f"[Jira {jira_id}] Manually Resolved by {current_user['full_name']}",
        body=(
            f"Hello {mgr_name},\n\n"
            f"Developer {current_user['full_name']} manually resolved Jira {jira_id} ({inc['service']}).\n"
            f"Resolution Notes: {req.resolution_notes}"
        ),
    )
    _increment_metrics(
        mttr_delta=45 if risk == "HIGH" else 30,
        revenue_delta=90000 if risk == "HIGH" else 40000,
    )
    add_new_learning_async(
        f"SOP-Manual-{incident_id}",
        inc["error_log"],
        req.resolution_notes,
    )
    _save_incident_record(inc)
    _recompute_system_status()
    log_incident_to_chroma_async(
        incident_id=inc["id"],
        service=inc["service"],
        error_log=inc["error_log"],
        risk_level=risk,
        status=inc["status"],
        root_cause=diagnosis["root_cause"],
        action_summary=inc["action_result"],
        jira_ticket_id=jira_id if jira_id != "N/A" else None,
        terminal_cpu=(inc.get("terminal_snapshot") or {}).get("cpu_percent"),
        terminal_mem=(inc.get("terminal_snapshot") or {}).get("memory_percent"),
    )
    return inc


@app.get("/api/jira-tickets")
def get_jira_tickets(current_user: Dict[str, Any] = Depends(get_current_user)):
    conn = get_connection()
    if current_user["role"] == "MANAGER":
        rows = conn.execute(
            "SELECT * FROM jira_tickets ORDER BY created_at DESC"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM jira_tickets WHERE assignee_id = ? ORDER BY created_at DESC",
            (current_user["id"],),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/incidents")
def get_incidents(current_user: Dict[str, Any] = Depends(get_current_user)):
    conn = get_connection()
    if current_user["role"] == "MANAGER":
        rows = conn.execute(
            "SELECT * FROM incidents ORDER BY created_at DESC"
        ).fetchall()
        ticket_rows = conn.execute("SELECT * FROM jira_tickets").fetchall()
    else:
        rows = conn.execute(
            """
            SELECT i.*
            FROM incidents i
            INNER JOIN jira_tickets j ON i.jira_ticket_id = j.ticket_id
            WHERE j.assignee_id = ?
            ORDER BY i.created_at DESC
            """,
            (current_user["id"],),
        ).fetchall()
        ticket_rows = conn.execute(
            "SELECT * FROM jira_tickets WHERE assignee_id = ?",
            (current_user["id"],),
        ).fetchall()
    conn.close()
    tickets_by_id = {dict(t)["ticket_id"]: dict(t) for t in ticket_rows}
    return [_hydrate_incident(r, tickets_by_id=tickets_by_id) for r in rows]


@app.get("/api/metrics")
def get_metrics(current_user: Dict[str, Any] = Depends(get_current_user)):
    return _get_metrics_dict()
