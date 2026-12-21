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

This MVP uses deterministic rules; there is **no language model, email/WhatsApp notification connector, GitHub automation, or autonomous merge/deploy configured**. It does not change deadlines, judge individual employees, issue disciplinary actions or automate business approvals. The schedule is a proposed default; review actual workdays and hours before production.

## Security and release limitations
This MVP needs a production security review before storing sensitive employee/client data. Limit access to trusted staff; configure edge rate-limiting, approved access and encrypted backups. Process-local login throttling is not a complete abuse defense. A single SQLite service does not provide high availability. Password recovery/account deactivation, MFA, shared enterprise identity, global policy configuration, email delivery, external AI and GitHub integrations remain on the roadmap.

## Codex collaboration
See AGENTS.md and ROADMAP.md. Work using reviewed Git commits and PRs; keep deployments under human-approved access and never commit secrets. GitHub CI tests each push and PR.

## Editing tasks
In Tasks, choose **Edit details** to revise the title, description, project, assignee, deadline or priority. Admins can edit across departments. Heads can edit when both the original and new project and assignee belong to their department. Changes preserve status and blockers and record changed field names in the audit log. Use **Update status** separately to report progress.
