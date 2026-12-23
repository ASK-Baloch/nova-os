# NOVA OS — delivery roadmap
## Stage 1 — functional operational MVP
- [x] Role-scoped accounts and password setup
- [x] Projects, assignments, status and blockers
- [x] Daily check-ins and accessible reporting
- [x] Scheduled monitoring and review history
- [x] Audit trail
- [ ] Push to the user's authorized private GitHub repo
- [ ] Deploy on authorized Ubuntu VPS with HTTPS and confirm login
- [ ] Onboard company team via private admin UI
## Stage 2 — approval and integrations
- [x] Task editing and reassignment
- [ ] Configurable approval matrix and project lifecycle
- [ ] GitHub project/repository integration with least-privilege app credentials
- [ ] Agent can propose project plans, issues and pull requests; human authorizes merge/deploy
- [x] Optional read-only OpenAI adapter with daily usage cap
- [ ] Approve model, data policy and secrets before enabling external calls
- [ ] External notifications with consent and delivery logs
- [x] Scheduled weekly executive summaries (rule-based snapshot and count changes)
- [ ] MFA, rate-limiting, centralized logs
## Stage 3 — sustained operation
- [ ] PostgreSQL migrations and backup automation for multi-worker scaling
- [ ] CI/CD staging and production with protected branches and approval gates
- [ ] Incident alerts, metrics and recovery plan
- [x] Client pipeline and internal quotation approval
- [ ] Cost estimation
