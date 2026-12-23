# Security Policy

## Reporting a Vulnerability

Please report security vulnerabilities privately rather than opening a public issue:

1. Use GitHub's **Security → Report a vulnerability** (private vulnerability reporting) once this repository is published, or
2. Email the maintainers with a minimal reproduction.

Include the affected component, reproduction steps, and impact assessment. You will receive an acknowledgement and a triage decision as soon as possible.

## Scope Notes

- **Secrets**: `SECRET_KEY`, `FIRST_SUPERUSER_PASSWORD` and `POSTGRES_PASSWORD` default to `changethis`; the app refuses these defaults outside development (`backend/app/core/config.py`). Never commit a real `.env` — local config lives at `backend/.env` and is gitignored (`backend/.env.example` is the template).
- **JWT revocation**: tokens carry `jti` / `ver`; password change, deactivation or deletion invalidates sessions. Revocation relies on Redis when configured; without Redis, global revocation uses `token_version` and the logout denylist is a no-op (documented degradation, design doc §5.1).
- **Rate limiting / denylist** are optional Redis facilities; when `REDIS_URL` is unset they degrade to no-ops by design.
- **RBAC escalation guards**: non-superuser admins cannot grant the `super_admin` role, cannot set `is_superuser`, cannot modify or delete superuser accounts and cannot touch the `super_admin` role (enforced in `backend/app/services/user_service.py` / `role_service.py`).
- **Deployment**: Compose files live in `backend/deploy/`; always pass `--env-file ../.env` from `backend/deploy/` so secrets are not duplicated into version control. Production runs behind Traefik with HTTPS (`compose.deploy.yml`).
- **SQLite data files** (`backend/database/*.db*`) are gitignored; do not commit runtime data.
