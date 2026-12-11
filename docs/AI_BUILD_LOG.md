# AI Build Log — Failure to Action Agent

This log records how AI tools accelerated the engineering of **Failure to Action Agent**, the key prompts used, what worked cleanly, and real issues AI produced that our team caught and fixed.

---

## 1. AI Tools Used & Ownership

| AI Tool | Role in Project | Artifacts Built / Powered |
| :--- | :--- | :--- |
| **Google Antigravity (Agentic IDE Assistant)** | Full-stack architecture, refactoring, test generation, and live browser QA | FastAPI RBAC endpoints, ChromaDB caching optimizations, Angular 22 standalone modules (`auth`, `command-center`, `developer-workspace`, `shared/components`), `46` pytest tests, `14` Angular Karma specs, live CDP verification scripts |
| **Google Gemini (`gemini-3.5-flash-lite` via `langchain-google-genai`)** | Embedded runtime reasoning engine | Structured JSON SRE diagnosis (`root_cause`, `risk_level`, `blast_radius`, `recommended_tool`, `action_summary`) grounded in retrieved ChromaDB SOPs |
| **ChromaDB ONNX `DefaultEmbeddingFunction`** | Embedded vector retrieval inside runtime RAG | Local embedding of `backend/runbooks.md` SOPs (`company_sops`) and incident history (`incident_logs`) |

---

## 2. Key Prompts Used During Development
1. **End-to-End Architecture & Workflow Prompt:** Built the three-tier risk workflow (`LOW` auto-fix vs `MEDIUM`/`HIGH` SOP check -> Jira ticket -> Manager assignment -> Email alert -> Developer Approve/Reject) backed by SQLite RBAC where the first signup becomes `MANAGER` and subsequent users become `EMPLOYEE`.
2. **RAG Latency & Pipeline Optimization Prompt:** Diagnosed slow end-to-end diagnosis times and added SHA-256 hash gating on `seed_initial_sops()`, `@lru_cache(maxsize=256)` on `retrieve_sop()`, startup embedding warmup, `thinking_budget=0` + `timeout=6.0` on `ChatGoogleGenerativeAI`, in-memory `_diagnosis_cache`, and serialized background ChromaDB writes (`ThreadPoolExecutor`).
3. **Comprehensive QA Audit Prompt:** Audited every backend module (`auth.py`, `database.py`, `rag_engine.py`, `tools.py`, `main.py`) and built a `46`-test `pytest` suite covering normal execution, boundary inputs, RBAC isolation, and LLM error/malformed JSON recovery.
4. **UI/UX Polish & Bug-Fix Prompt:** Implemented deduplicated PrimeNG toast notifications on error simulation, smooth CSS-grid collapsible panels with 6 soft color tones, `Failure to Action Agent` SVG branding, signup-to-login redirection fix, subtle red highlighting on newly assigned developer Jira tickets, and natural-height panel spacing (`items-start`).

---

## 3. What Worked Well
- **Resilient Hybrid Design:** Pairing Gemini + Jira Cloud + SMTP with deterministic local fallbacks (`_fallback_diagnosis`, SQLite `jira_tickets`, SQLite `email_logs`) kept the product testable offline and resilient to API hiccups.
- **Preloaded Dashboard State (`DashboardStateService`):** Pre-fetching `/api/dashboard` during login removed blank loading flashes when entering `/manager` or `/developer`.
- **Automated Regression Suites:** Having both fast isolated `pytest` fixtures and headless Chrome Karma specs caught UI regressions immediately after edits.

---

## 4. What AI Got Wrong (and How We Caught & Fixed It)
1. **PrimeNG / Angular Template `@let` Build Failure:** Early `p-select` template syntax conflicted with the Angular compiler during `ng serve`, throwing `Incomplete block "let itemTemplateRef"`. Fixed by aligning Angular CLI / compiler and PrimeNG 22 template syntax.
2. **Auto-Login Security / Navigation Bug on Signup:** Initial `AuthService.signup()` saved the JWT into `localStorage` and redirected users straight into the dashboard without logging in. Caught during end-to-end review and fixed so `/signup` skips `persistSession()` and routes to `/login?registered=1` for explicit login.
3. **Karma Builder Failure on `primeicons.css` Import:** Importing `primeicons/primeicons.css` inside `src/styles.css` broke `@angular-devkit/build-angular:karma` webpack font resolution, and stale dev servers failed to show PrimeIcon glyphs. Fixed by moving `primeicons.css` into `angular.json` style arrays and switching brand and collapse-chevron icons to inline SVGs.
4. **`OnPush` Change Detection & Test Mismatch on Jira Highlight:** Calling `comp.onSelectIncident()` directly in Karma didn't re-render the template highlight clear state until triggered via the real DOM click binding `(click)="onSelectIncident(inc)"`, verified cleanly in Chrome Headless (`14 SUCCESS`).
5. **Merge Marker Left in `README.md`:** A prior git pull left conflict markers (`<<<<<<< HEAD` / `# Hackathon-FTA`) in `README.md`; caught and replaced with clean clean-machine setup docs.
