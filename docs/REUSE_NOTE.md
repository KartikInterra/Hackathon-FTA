# Reuse Note — Plugging Into a Ferfier Solution & Pilot Plan

## 1. How This Plugs Into a Ferfier Solution
**Failure to Action Agent** is built as a decoupled, API-first AIOps triage and remediation accelerator (FastAPI backend + standalone Angular UI modules) that slots cleanly into an existing Ferfier observability, cloud operations, or service-management ecosystem:

- **Alert Ingestion Seam:** Existing Ferfier monitoring tools (Prometheus, Alertmanager, Grafana, or containerized service logs) can push alerts directly into `POST /api/webhooks/alertmanager` or `POST /api/terminal/ingest` without changing upstream instrumentation.
- **Enterprise Runbook Knowledge Seam:** Replacing [backend/runbooks.md](file:///d:/Failure_To_Action-Agent/backend/runbooks.md) with Ferfier's domain-specific SOPs automatically re-indexes ChromaDB on startup (`seed_initial_sops()` uses SHA-256 change detection), immediately grounding Gemini diagnoses in Ferfier procedures.
- **ITSM & Notification Seam:** [tools.py](file:///d:/Failure_To_Action-Agent/backend/tools.py) already supports Jira Cloud REST API v3 (`/rest/api/3/issue`) and STARTTLS SMTP (`587`) alongside local fallbacks, enabling immediate integration with Ferfier's Jira projects and corporate mail relay.
- **Frontend Component Reuse:** The Angular 22 UI is organized into standalone feature components (`CommandCenterComponent`, `DeveloperWorkspaceComponent`, `AgentBrainComponent`, `ActionCenterComponent`) and shared primitives (`CollapsiblePanelComponent`, `NotificationService`) that can embed directly into a Ferfier operations portal or run standalone.

## 2. What It Would Take to Pilot with Ferfier
A low-risk, 3-step pilot can move from hackathon prototype to live staging validation:

1. **Configuration & Knowledge Swap (Days 1–2):**
   - Replace `backend/runbooks.md` with 15–25 real Ferfier L1/L2 incident runbooks.
   - Configure production `AUTH_SECRET`, `GEMINI_API_KEY` (or Vertex AI endpoint), Ferfier Jira project credentials, and corporate SMTP relay in environment secrets.
   - Move persistence from local SQLite (`failure_agent.db`) to managed PostgreSQL for multi-worker concurrency and backup retention.
2. **Shadow / Recommend-Only Pilot (Weeks 1–2):**
   - Point staging Prometheus Alertmanager webhooks to `/api/webhooks/alertmanager` with automated remediation hooks disabled (triage + Jira ticket + cited SOP + recommended fix only).
   - Measure **Root-Cause Agreement Rate** and **SOP Citation Accuracy** with Ferfier on-call engineers against historical incident tickets.
3. **Guarded Production Rollout (Weeks 3–4):**
   - Connect SSO/OIDC (e.g., Okta / Entra ID) in place of local signup, map `clear_cache` / `restart_service` / `reset_db_pool` to audited Kubernetes/CI-CD webhooks, and retain mandatory human approval for all `MEDIUM` and `HIGH` severity changes.
