# Failure to Action Agent

An autonomous Site Reliability Engineering (SRE) agent that ingests application failures, Prometheus Alertmanager webhooks, and live terminal error logs, retrieves matching Standard Operating Procedures (SOPs) from **ChromaDB**, diagnoses root cause and blast radius with **Google Gemini (LangChain)**, and routes remediation by risk severity with **Jira ticket creation**, **Email notifications**, and **role-based Manager / Developer dashboards**.

---

## Submission Documents

- **Solution Brief (1 Page):** [docs/SOLUTION_BRIEF.md](docs/SOLUTION_BRIEF.md)
- **AI Build Log:** [docs/AI_BUILD_LOG.md](docs/AI_BUILD_LOG.md)
- **Security & Responsible-AI Note:** [docs/SECURITY_AND_RESPONSIBLE_AI.md](docs/SECURITY_AND_RESPONSIBLE_AI.md)
- **Reuse Note (Ferfier Integration & Pilot Plan):** [docs/REUSE_NOTE.md](docs/REUSE_NOTE.md)

---

## Core Workflow & Features

1. **Three-Tier Risk Classification (`LOW` / `MEDIUM` / `HIGH`)**
   - **LOW Risk** (e.g., Redis cache overflow, hung worker restart): Auto-resolved immediately by the agent (`clear_cache` / `restart_service`), logged in SQLite & ChromaDB, with summary email to the Manager.
   - **MEDIUM Risk** (e.g., Payment 504 timeout, PostgreSQL connection pool exhaustion): Queries ChromaDB SOP embeddings, raises a Jira ticket (`FTA-101+` locally or real Jira Cloud issue), and waits for Manager assignment.
   - **HIGH Risk** (e.g., Checkout `NullPointerException`): Queries ChromaDB SOP, raises a Jira ticket + GitHub Pull Request reference, and waits for Manager assignment.

2. **Role-Based Access Control (SQLite Auth + HMAC-SHA256 Tokens)**
   - **First Signup = Manager (`MANAGER`):** Automatically receives Manager privileges with access to the **Manager Command Center** (`/manager`), failure simulator, terminal log ingest, registered developers list, and **All Jira Tickets Tracker**.
   - **Subsequent Signups = Developers (`EMPLOYEE`):** Automatically routed to the **Developer Workspace** (`/developer`), viewing **only Jira tickets assigned to them** (with soft-red visual highlighting for newly assigned tickets until acknowledged) and their **Email Notifications** inbox.
   - Signing up redirects explicitly to `/login` for authentication; unauthenticated access to `/manager` or `/developer` redirects back to `/login`.

3. **Manager Assignment, Email Alerts & Human-in-the-Loop Decision**
   - Manager assigns any registered developer to an open Jira ticket.
   - Developer receives an Email notification (via real SMTP if configured, or persisted in SQLite `email_logs` and displayed in-app) containing the Jira ID, assigned developer name, error details, and proposed agent resolution.
   - Developer chooses:
     - **Approve: Let Agent Resolve** — Agent executes the proposed fix immediately, closes the Jira ticket (`DONE (AGENT RESOLVED)`), updates KPIs, and records the learning in ChromaDB.
     - **Reject: I'll Fix Manually** — Moves Jira to `IN_PROGRESS (MANUAL FIX)` so the developer can solve it manually and close the ticket once resolved.

4. **Terminal Telemetry & ChromaDB Logging**
   - Captures host CPU, memory, disk, and error-rate telemetry (`collect_terminal_metrics`).
   - Supports direct terminal error ingestion (`POST /api/terminal/ingest`) and Prometheus Alertmanager webhooks (`POST /api/webhooks/alertmanager`), indexing incident logs asynchronously in ChromaDB (`incident_logs` collection).

---

## Project Structure

```text
Failure_To_Action-Agent/
├── .gitignore
├── README.md
├── docs/
│   ├── SOLUTION_BRIEF.md               # 1-page architecture, problem & data overview
│   ├── AI_BUILD_LOG.md                 # AI tools, prompts, wins & bugs caught
│   ├── SECURITY_AND_RESPONSIBLE_AI.md  # Guardrails, data handling & break test
│   └── REUSE_NOTE.md                   # Ferfier solution integration & pilot plan
├── backend/
│   ├── .env.example                    # Environment variable template
│   ├── auth.py                         # HMAC-SHA256 tokens & RBAC dependencies
│   ├── database.py                     # SQLite schema, bcrypt hashing & user queries
│   ├── main.py                         # FastAPI server, LLM pipeline & REST APIs
│   ├── pytest.ini                      # Pytest configuration
│   ├── rag_engine.py                   # ChromaDB SOP RAG & async incident logging
│   ├── requirements.txt                # Python dependencies
│   ├── runbooks.md                     # Company SOP knowledge base (SOP-101..105)
│   ├── tools.py                        # Remediation, Jira Cloud/local, SMTP/local & metrics
│   └── tests/                          # Pytest unit & API integration test suite
└── frontend/
    ├── .postcssrc.json                 # Tailwind CSS v4 PostCSS config
    ├── angular.json
    ├── package.json
    └── src/app/
        ├── core/
        │   ├── guards/                 # authGuard, managerGuard, developerGuard, guestGuard
        │   ├── interceptors/           # Bearer token & 401 authInterceptor
        │   ├── models/                 # TypeScript interfaces
        │   └── services/               # AuthService, AgentService, DashboardStateService, NotificationService
        ├── features/
        │   ├── auth/                   # Login & Signup pages
        │   ├── command-center/         # Manager UI (KPIs, Jira Tracker, Simulator, Brain, Action Center)
        │   └── developer-workspace/    # Developer UI (Highlighted Assigned Jira, Email Inbox, Approval)
        ├── shared/components/          # BrandLogoComponent & CollapsiblePanelComponent
        ├── app.config.ts               # HttpClient + PrimeNG Aura Dark Theme + MessageService
        └── app.routes.ts               # Lazy-loaded RBAC routes
```

---

## Clean-Machine Quick Start (< 15 Minutes)

### Prerequisites
- **Python** 3.10 – 3.13
- **Node.js** 20+ (tested with Node 26 / npm)
- **Google Gemini API Key** (`GEMINI_API_KEY`) — optional offline fallback works even if unavailable/rate-limited

### 1. Backend Setup (FastAPI + ChromaDB + SQLite)

**Windows (PowerShell):**
```powershell
cd backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend\.env: set GEMINI_API_KEY (and optional AUTH_SECRET, JIRA_*, SMTP_*)
.\venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000 --reload
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env: set GEMINI_API_KEY (and optional AUTH_SECRET, JIRA_*, SMTP_*)
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Backend runs at `http://localhost:8000` (interactive API docs at `http://localhost:8000/docs`).  
On first startup, `init_db()` initializes `backend/failure_agent.db` and `seed_initial_sops()` embeds `backend/runbooks.md` into `backend/chroma_db`.

### 2. Frontend Setup (Angular 22 + PrimeNG 22 + Tailwind v4)

In a second terminal:
```powershell
cd frontend
npm install
npm start
```

Open **`http://localhost:4200`**:
1. Click **Sign up** and register the first account — this automatically initializes the **Manager** account and redirects to `/login`.
2. Sign in as **Manager** to open `/manager`.
3. Open a private window (or log out), register another user via `/signup`, and sign in to enter the **Developer Workspace** (`/developer`).

### Optional Integrations (`backend/.env`)
- **Real Jira Cloud:** Set `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, and `JIRA_PROJECT_KEY`. If unset or unreachable, tickets fall back automatically to the local SQLite Jira board (`FTA-101+`).
- **Real SMTP Email:** Set `SMTP_HOST`, `SMTP_PORT=587`, `SMTP_USER`, `SMTP_PASS` (e.g., Gmail App Password), and `SMTP_FROM`. If unset or unreachable, emails fall back to SQLite `email_logs` (`LOCAL_MAILBOX`) and still render in-app.

---

## Running Tests & Production Build

**Backend (`pytest` — 46 tests, isolated temp SQLite & ChromaDB fixtures):**
```powershell
cd backend
.\venv\Scripts\pytest.exe
```

**Frontend (`ng test` — 14 Jasmine/Karma unit tests & production build):**
```powershell
cd frontend
npx ng test --watch=false --browsers=ChromeHeadless
npm run build
```
