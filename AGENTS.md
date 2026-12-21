# NOVA OS — Codex project instructions
- NOVA OS is an internal operations platform for a hybrid technology business.
- Preserve confidentiality: no passwords, API keys, personal staff records or live database contents in Git.
- Run python -m unittest discover -s tests -v and node --check static/app.js before committing.
- Enforce authorization on the server, not only the UI; add cross-department access tests to every new endpoint.
- Keep changes small and reviewable. Use feature branches, pull requests and CI; never bypass human approval on production deployments.
- Use deterministic monitoring for deadlines, blockers and missing updates. Clearly label automated rules versus language-model output. Do not automate employee discipline or contractual approvals.
- Record database schema changes with migrations and backup/restore instructions. Do not edit a production database directly.
- Follow ROADMAP.md; verify deployment and health checks before saying a feature is live.
