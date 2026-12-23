# NOVA OS
Private operations management for IBtech Nova. This is a functional, locally testable MVP rather than a finished enterprise or fully autonomous AI agent. It includes account login, department-scoped projects/tasks, daily check-ins, audit events and rule-based scheduled operations reports. No sample employee data or credentials are included.

## Local development
Requires Python 3.12+ and a virtual environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python app.py create-admin admin@example.com "Administrator"
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. The admin creation command asks for a password interactively. Do not reuse a real password in development. The app creates the database in `data/`, excluded from Git.

```bash
python -m unittest discover -s tests -v
node --check static/app.js
```

## Production on Ubuntu with Docker
Before deployment, authorize the repository and VPS access using an appropriate secure access method. Do not paste any SSH private key or production password into chat. Use the actual domain, DNS A/AAAA record(s), HTTPS and an approved backup location. Confirm ports 80 and 443 are available and not used by an existing reverse proxy. If they are used, adapt the reverse-proxy configuration instead of overwriting existing services.

```bash
git clone git@github.com:YOUR-GITHUB-OWNER/nova-os.git
cd nova-os
cp .env.example .env
# Edit .env: set NOVA_DOMAIN to your real DNS name, e.g. ops.yourcompany.com
docker compose up -d --build
docker compose exec nova python app.py create-admin admin@yourcompany.com "Administrator"
docker compose ps
docker compose logs --tail=50 nova caddy
```

Caddy terminates TLS. The application is not mapped to a public host port. Its cookies are Secure, HttpOnly and SameSite=Strict in production. The container uses a volume for its SQLite DB and runs a single app worker. DNS, certificates and security configuration must be checked live.

Open the HTTPS domain and sign in with the newly created admin. Create employees using their verified work email and temporary unique passwords. The app requires a password change at first login. Access roles: admin (all departments), head (own department), member (own assigned tasks). Assign admins only after founders approve executive access. Follow your established hierarchy; do not promote unnamed members by assumption.

For upgrades, take and verify a database backup, use a reviewed Git commit, rebuild, check health, then test an authenticated workflow. Run `docker compose logs` and verify the app before making a release public. Keep one worker for the scheduler. Never expose the SQLite volume or backups publicly.

### Backup and restore
Use SQLite's live backup API (not an uncoordinated file copy of a WAL database). Example:

```bash
docker compose exec -T nova python - <<'PY'
import sqlite3
from pathlib import Path
src=sqlite3.connect('/data/nova.sqlite3')
dst=sqlite3.connect('/data/nova-backup.sqlite3')
src.backup(dst)
dst.close(); src.close()
PY
docker compose cp nova:/data/nova-backup.sqlite3 ./nova-backup.sqlite3
```

Store encrypted backups off-server under restricted access. Test restoration in a separate staging environment. Never restore or replace the live DB without stopping the app and confirming the backup is correct.

## Operations monitoring
The running app creates persisted review snapshots for each department and the company at 09:00, 14:00 and 18:00 Asia/Karachi on Monday–Friday. The scheduler runs every minute and uses unique scope/slot keys to avoid duplicate scheduled reports. If offline, it catches up the latest eligible slot on the current workday, not every missed historical slot. Leadership can run a report on demand. Reports identify overdue work, blocked tasks, due dates in the next two days and missing daily check-ins.

This MVP uses deterministic rules; the optional assistant is separate. There is **no email/WhatsApp notification connector, GitHub automation, or autonomous merge/deploy configured**. It does not change deadlines, judge individual employees, issue disciplinary actions or automate business approvals. The schedule is a proposed default; review actual workdays and hours before production.

## Security and release limitations
This MVP needs a production security review before storing sensitive employee/client data. Limit access to trusted staff; configure edge rate-limiting, approved access and encrypted backups. Process-local login throttling is not a complete abuse defense. A single SQLite service does not provide high availability. Self-service recovery, MFA, shared enterprise identity, global policy configuration, email delivery and GitHub integrations remain on the roadmap.

## Codex collaboration
See AGENTS.md and ROADMAP.md. Work using reviewed Git commits and PRs; keep deployments under human-approved access and never commit secrets. GitHub CI tests each push and PR.

## Editing tasks
In Tasks, choose **Edit details** to revise the title, description, project, assignee, deadline or priority. Admins can edit across departments. Heads can edit when both the original and new project and assignee belong to their department. Changes preserve status and blockers and record changed field names in the audit log. Use **Update status** separately to report progress.

## Local operations suite (phases 1–4)

On first startup, init applies the additive SQLite migration in suite.py to a version 0 database and sets user_version to 1. Before upgrading an existing workspace, make and verify a backup using the procedure above. To roll back, stop the app, restore the pre-upgrade backup using the matching previous code and verify health and login. A restore discards changes since the backup.

1. Command center links to current notifications, approvals and waiting tasks. Drag cards on Kanban or select a title to update it. Calendar groups deadlines, department events, contact follow-ups and quotation expiry dates. Team lets admins deactivate, restore and reset other accounts. Reset revokes sessions and requires a password change.
2. Members submit requests and read department articles. Heads and admins publish articles, set open-task capacity (default five), link prerequisites and review requests within scope. Authors cannot decide their own requests or quotes. A second eligible account is required. Completed dependents must be reopened before their prerequisites.
3. In CRM, qualify leads and convert them to clients. Choose the matching department and client for quotations. Approval records an internal decision only. Finance is an admin-only cash ledger in PKR with optional client links. Record actual payments separately. Records are append-only except for workflow transitions.
4. Automations generate leadership inbox reminders for blocked, overdue and due-today tasks when the dashboard reloads. Use Refresh in Notifications to re-evaluate. These are current alerts, not a delivery archive. Weekly snapshots compare task counts against the last saved Friday review. The scheduler must be running on Friday between 18:00 and midnight local time.

## Agent workforce (phases 5?9)

Open **Agent center** to review reports, see the daily plan and route support. Admins can run an immediate review, pause or resume scheduling, set the daily model call limit and configure each agent. **NOVA AI** answers scoped questions and drafts checklists or daily updates. Its My work option narrows task and decision context to the signed-in person. Idle overview, agent center and inbox screens refresh each minute. The service must stay running for automation.

### Reporting and access

NOVA combines task counts, overdue and blocked task IDs, dependencies, capacity, follow-ups, pending approvals and timestamped specialist snapshots. Reports are saved and notifications delivered in the application. ATLAS serves Technology, PULSE serves Marketing & BD, NEXUS serves Commercial and ORBIT serves Operations. Leadership uses NOVA. LEDGER summarizes recorded cash in PKR, AURA checks missing updates and requests, and ARCHIVE checks knowledge coverage. These are roles in one Python process sharing a scheduler. They use the records already in NOVA OS. Cash totals reflect recorded entries only.

Only admins see company-wide reports and LEDGER. Department heads see their own operational reports. Leadership users without admin rights can ask scoped NOVA questions but cannot access executive reports. Members see their assignments and submitted support requests. AURA and ARCHIVE assistants work within each caller's permissions. Chat history belongs to the signed-in account. The newest 40 exchanges and up to 20 explicit preferences per user are stored in SQLite. Users can remove individual entries. Avoid entering secrets. Previously saved reports and conversations are historical snapshots.

### Autonomy and scheduling

- Level 0 disables an agent. Level 1 observes and reports. Level 2 adds advice and proposes requests for cross-team prerequisites. Level 3 adds routine in-app reminders and alerts and is the default. Level 4 automatically dispatches those dependency requests. Members can request help explicitly. Their messages always require lead or admin review before delivery.
- A source head or admin sends or rejects a proposal. A destination head or admin accepts and resolves it. Requests automatically close when the underlying dependency clears. Automatic requests share a generic message. Each department sees only its own side of the task link. Review free text before forwarding.
- The service checks dependencies, blocked tasks and overdue work every minute and flags requests unchanged for 24 hours to admins. Normal weekday slots default to 08:30, 09:00, 10:00, 12:00, 14:00, 16:00, 17:30, 18:00 and 18:30 in NOVA_TIMEZONE. Each agent catches up the latest eligible slot for the current day. NOVA also compares snapshots on Fridays and at month-end from 18:30 until midnight. No retroactive backfill for missed days. Per-agent schedule edits affect weekday slots. The older Operations agent review schedule is separate.
- Pause all stops future cycles including legacy scheduled reviews and assistant requests. Already started work may finish. Human decisions and manual record edits remain available. NOVA_AGENT_ENABLED=false disables the background scheduler on startup. Run one app worker. Agents cannot authorize contracts or payments, discipline staff, message external parties or deploy code.

### Optional models

With no model configured, deterministic summaries, keyword search, reminders, coordination and reports run locally. For model-assisted answers choose one approved provider in the server environment. Never commit credentials.

- NOVA_LOCAL_MODEL selects an already-running chat-completions-compatible service at http://127.0.0.1:11434/v1/chat/completions on the app host. This takes precedence over OpenAI. The model server and weights are separate. Container loopback is inside the container.
- NOVA_AI_MODEL and OPENAI_API_KEY enable the OpenAI Responses adapter. It sets store=false. Review provider retention and company data policies before enabling. The interactive UI defaults to local rules. Model calls may include the question, configured focus and up to 8,000 characters of scoped evidence including personal notes, recent exchanges, names, blockers, article excerpts and authorized reports.
- NOVA_SCHEDULED_ANALYSIS=true separately opts into generated commentary on NOVA reports, including manual runs. The configured provider receives the executive rule summary including risk IDs, department metrics and recorded financial totals. Generated text is labeled and advisory. The model has no write tools.
- All model attempts including failed requests share a daily company call ceiling (default 30, set 0 for rules only). Output is capped at 600 tokens per call. This bounds calls, not currency costs. The rule report survives model failure or quota exhaustion.

### Migration and verification

Back up and verify the database as described above before upgrading. Startup applies version 1 if necessary, then agents.py adds version 2 tables in a transaction and seeds the registry. For rollback, stop the app, restore the verified pre-upgrade backup with the prior code and verify login and health. Restoring discards later changes. Keep backups outside Git.

Run the original tests plus node --check static/suite.js, node --check static/agents.js and node tests/views.js. On Windows with Chrome installed, python tests/browser_workforce.py checks the agent workflow using an isolated temporary profile and database.
