<<<<<<< HEAD
# Failure-to-Action AI Agent

An autonomous Site Reliability Engineering (SRE) agent that ingests application failures and live terminal error logs, retrieves matching Standard Operating Procedures (SOPs) from **ChromaDB**, diagnoses root cause and blast radius with **Google Gemini (LangChain)**, and routes remediation by risk severity with **Jira ticket assignment**, **Email notifications**, and **role-based Manager / Developer dashboards**.

---

## Core Workflow & Features

1. **Three-Tier Risk Classification (`LOW` / `MEDIUM` / `HIGH`)**
   - **LOW Risk** (e.g., Redis cache overflow, hung worker restart): Auto-resolved immediately by the agent (`clear_cache` / `restart_service`), logged in SQLite & ChromaDB, with summary email to the Manager.
   - **MEDIUM Risk** (e.g., Payment 504 timeout, PostgreSQL connection pool exhaustion): Checks ChromaDB SOP embeddings, raises a Jira ticket (`FTA-101+`), and waits for Manager assignment.
   - **HIGH Risk** (e.g., Checkout `NullPointerException`): Checks ChromaDB SOP, raises a Jira ticket + GitHub Pull Request, and waits for Manager assignment.

2. **Role-Based Access Control (SQLite Auth)**
   - **First Signup = Manager (`MANAGER`):** Automatically receives Manager privileges with access to the **Manager Command Center** (`/manager`), failure simulator, terminal log ingest, registered developers list, and **All Jira Tickets Tracker**.
   - **Subsequent Signups = Developers (`EMPLOYEE`):** Automatically routed to the **Developer Workspace** (`/developer`), viewing **only Jira tickets assigned to them** and their **Email Notifications** inbox.

3. **Manager Assignment, Email Alerts & Human-in-the-Loop Decision**
   - Manager assigns any registered developer to an open Jira ticket.
   - Developer receives an Email notification (via SMTP if configured, or persisted in SQLite `email_logs` and displayed in-app) containing the Jira ID, assigned developer name, error details, and proposed agent resolution.
   - Developer chooses:
     - **Approve: Let Agent Resolve** — LLM agent executes the fix immediately, closes the Jira ticket (`DONE (AGENT RESOLVED)`), updates KPIs, and logs the learning to ChromaDB.
     - **Reject: I'll Fix Manually** — Moves Jira to `IN_PROGRESS (MANUAL FIX)` so the developer can solve it manually and close the ticket once resolved.

4. **Terminal Telemetry & ChromaDB Logging**
   - Captures host CPU, memory, disk, and error-rate telemetry (`collect_terminal_metrics`).
   - Supports direct terminal error ingestion (`POST /api/terminal/ingest`) and stores semantic incident logs in ChromaDB (`incident_logs` collection) with non-blocking background indexing.

---

## Project Structure

```text
Failure_To_Action-Agent/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example          # Environment variable template
│   ├── auth.py               # HMAC-SHA256 bearer tokens & RBAC guards
│   ├── database.py           # SQLite schema & user/employee queries
│   ├── main.py               # FastAPI server, LLM pipeline & REST APIs
│   ├── pytest.ini            # Pytest configuration
│   ├── rag_engine.py         # ChromaDB SOP RAG & async incident logging
│   ├── requirements.txt      # Python dependencies
│   ├── runbooks.md           # Company SOP knowledge base
│   ├── tools.py              # Remediation tools, Jira, Email & terminal metrics
│   └── tests/                # Comprehensive pytest unit & integration suite
└── frontend/
    ├── .postcssrc.json       # Tailwind CSS v4 PostCSS config
    ├── angular.json
    ├── package.json
    └── src/app/
        ├── core/
        │   ├── guards/       # authGuard, managerGuard, developerGuard, guestGuard
        │   ├── interceptors/ # Bearer token & 401 authInterceptor
        │   ├── models/       # TypeScript interfaces
        │   └── services/     # AuthService, AgentService, DashboardStateService
        ├── features/
        │   ├── auth/         # Login & Signup pages
        │   ├── command-center/        # Manager UI (KPIs, Jira Tracker, Simulator, Brain, Action Center)
        │   └── developer-workspace/   # Developer UI (Assigned Jira, Email Inbox, Approval Controls)
        ├── app.config.ts     # HttpClient + PrimeNG Aura Dark Theme config
        └── app.routes.ts
```

---

## Local Setup & Running

### 1. Backend (FastAPI + ChromaDB + SQLite)
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend\.env and set GEMINI_API_KEY
.\venv\Scripts\uvicorn.exe main:app --reload
```
Backend runs at `http://localhost:8000` (Swagger docs at `http://localhost:8000/docs`).

### 2. Frontend (Angular 22 + PrimeNG 22 + Tailwind v4)
```powershell
cd frontend
npm install
npm start
```
Frontend runs at `http://localhost:4200`. Sign up the first user to initialize the **Manager** account, then sign up additional accounts for **Developers**.

---

## Running Tests

Run the backend `pytest` suite (46 unit & API integration tests using isolated temporary SQLite & ChromaDB fixtures):

```powershell
cd backend
.\venv\Scripts\pytest.exe
```
=======
# Hackathon-FTA
>>>>>>> fc78917d7957bbd53df8ec8e91336d2f958e9757
