# Solution Brief — Failure to Action Agent

**Track:** Track B (Agentic Failure Investigation & Remediation)  
**Project Name:** Failure to Action Agent

---

## 1. Problem Statement
When a production microservice, database pool, or payment gateway fails, engineering teams lose critical minutes switching across terminal logs, static wiki runbooks, Jira boards, and email threads. Low-risk operational blips (e.g., Redis cache saturation) waste engineer time, while medium/high-severity failures require fast root-cause diagnosis grounded in company Standard Operating Procedures (SOPs) before a developer can safely approve a fix.

## 2. Target Users
- **SRE / Engineering Manager (`/manager` — Command Center):** Monitors live host telemetry (`CPU`, `Memory`, `Disk`, error rate), ingests or simulates service failures, inspects cited ChromaDB SOP matches and AI blast-radius diagnoses, assigns Jira tickets to registered developers, and tracks all open/resolved Jira tickets.
- **Software Developer (`/developer` — Developer Workspace):** Receives assigned Jira tickets (highlighted in soft red until viewed/acknowledged) and email notifications containing the exact error log, matched SOP, and proposed remediation, then chooses **Approve: Let Agent Resolve** or **Reject: I'll Fix Manually**.

## 3. System Architecture

```mermaid
flowchart LR
    subgraph Client ["Angular 22 + PrimeNG 22 + Tailwind v4 UI"]
        Auth["Login / Signup + RBAC Guards"]
        Mgr["Manager Command Center (/manager)"]
        Dev["Developer Workspace (/developer)"]
    end

    subgraph API ["FastAPI Backend (backend/main.py)"]
        Orch["Auth / RBAC + Incident Orchestrator"]
        Prompt["LangChain + Gemini (gemini-3.5-flash-lite)"]
        Fallback["Deterministic Fallback Diagnosis"]
        Tools["Remediation Tools + Host Telemetry"]
    end

    subgraph Storage ["Persistence & Vector RAG"]
        SQLite[("SQLite (failure_agent.db): users, incidents, jira_tickets, email_logs, metrics_state")]
        Chroma[("ChromaDB (chroma_db): company_sops & incident_logs")]
    end

    subgraph External ["External Integrations (with Local Fallbacks)"]
        Jira["Jira Cloud REST API v3"]
        SMTP["SMTP Server (STARTTLS :587)"]
        Hooks["Prometheus Alertmanager / Terminal Ingest"]
    end

    Hooks --> Orch
    Auth --> Orch
    Mgr --> Orch
    Dev --> Orch
    Orch <--> Chroma
    Orch --> Prompt
    Prompt -. "timeout / malformed fallback" .-> Fallback
    Orch --> Tools
    Orch <--> SQLite
    Tools --> Jira
    Tools --> SMTP
```

## 4. Data Used & Grounding Pipeline
1. **Standard Operating Procedures ([backend/runbooks.md](file:///d:/Failure_To_Action-Agent/backend/runbooks.md)):** Five structured operational SOPs (`SOP-101` API Cache Overflow `[LOW]`, `SOP-102` Worker Hang `[LOW]`, `SOP-103` Payment Gateway 504 `[MEDIUM]`, `SOP-104` DB Connection Pool Timeout `[MEDIUM]`, `SOP-105` Checkout NullPointerException `[HIGH]`), synced into ChromaDB (`company_sops`) with SHA-256 change detection and ONNX `DefaultEmbeddingFunction`.
2. **Failure Signals & Telemetry:** Preconfigured scenarios (`POST /api/simulate-failure`), live terminal error lines (`POST /api/terminal/ingest`), Prometheus Alertmanager JSON alerts (`POST /api/webhooks/alertmanager`), and live host telemetry (`CPU %`, `Memory %`, `Disk %`, `Error Rate %` via `collect_terminal_metrics()`).
3. **Diagnosis & Closed-Loop Learning:** Matched SOP text and live telemetry feed the Gemini diagnosis prompt (`Using ONLY the SOP...`) to return structured JSON (`root_cause`, `risk_level`, `blast_radius`, `recommended_tool`, `action_summary`). Approved resolutions log back into ChromaDB (`incident_logs` + `sop_learned_*`) to keep future lookups grounded and fast.
