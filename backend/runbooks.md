# SOP-101: API Cache Overflow
- Error Pattern: Redis cache memory > 90% or CacheOverflowException
- Risk Level: LOW
- Jira Required: NO (Auto-Remediate)
- Action: Clear non-essential Redis cache keys automatically using clear_cache and verify latency.

# SOP-102: Server Health / Worker Hang
- Error Pattern: Worker process unresponsive, OOM warning, or HTTP 502 health check restart required
- Risk Level: LOW
- Jira Required: NO (Auto-Remediate)
- Action: Automatically restart the hung application worker using restart_service and verify 200 OK.

# SOP-103: Payment Gateway 504 Timeout
- Error Pattern: HTTP 504 Gateway Timeout on /api/payment or payment-worker connection pool exhausted
- Risk Level: MEDIUM
- Jira Required: YES (Manager Assigns Developer)
- Action: Check SOP, raise Jira ticket for Manager to assign a developer, send Email notification with Jira ID, error details, and proposed fix (restart_service), and execute on developer approval or let developer solve manually.

# SOP-104: Database Connection Pool Timeout
- Error Pattern: PostgreSQL / SQLite database timeout, FATAL remaining connection slots reserved, or DBQueryTimeoutException
- Risk Level: MEDIUM
- Jira Required: YES (Manager Assigns Developer)
- Action: Check SOP, raise Jira ticket for Manager to assign a developer, send Email notification with Jira ID, error details, and proposed fix (reset_db_pool), and execute on developer approval or let developer solve manually.

# SOP-105: Checkout NullPointer Exception
- Error Pattern: NullPointerException in checkout_service.py or critical unhandled code bug
- Risk Level: HIGH (Code Change Required)
- Jira Required: YES (Manager Assigns Developer)
- Action: DO NOT auto-deploy. Raise Jira ticket & GitHub Pull Request, let Manager assign a developer, notify developer via Email with Jira ID, error details, and proposed PR patch, and await approval or manual resolution.
