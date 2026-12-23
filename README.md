# FastAPI-Template (RBAC Edition)

English | [简体中文](README.zh-CN.md)

A production-ready full-stack starter built on top of [full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template), extended with a complete **RBAC permission system** (roles / permissions / departments / data scopes / role hierarchy / frontend permission tree) and a **pluggable persistence layer** (SQLite by default; PostgreSQL / MySQL / Redis optional).

## Features

- **RBAC** — 27 system permission codes (`resource:action`), builtin roles (`super_admin` / `admin` / `user`), role hierarchy inheritance (single-parent chain, cycle-safe), data scopes (`ALL` / `DEPT_AND_BELOW` / `DEPT` / `SELF` / `CUSTOM`), dynamic menus, route- and button-level guards.
- **Pluggable persistence** — `PersistenceProvider` SPI routed by URL scheme; SQLite / PostgreSQL / MySQL share a SQLAlchemy core, Redis is an optional KV provider. Adding a database = adding one provider class (or a third-party plugin via `DB_PROVIDER_PLUGINS`).
- **Pluggable security facilities** — optional Redis for permission cache, JWT logout denylist and login rate limiting; everything degrades gracefully when Redis is unconfigured.
- **Revocable JWT** — tokens carry `jti` / `ver`; password change, deactivation or deletion invalidates sessions globally.
- **Frontend** — React 19 + TypeScript + Vite + TanStack Router/Query + Tailwind CSS 4 + shadcn/ui, built into `backend/app/frontend` and served by FastAPI on the same origin (deep-link safe).
- **Backend-centric layout** — all backend code, environment files, scripts and deployment (Docker Compose / Dockerfile) live under `backend/`; the repository root stays minimal and hosts the cross-stack feature tests in `tests/`.
- **Quality gates** — pytest test suites (backend implementation tests + root-level feature tests), coverage ≥ 90%, ruff, mypy (strict), `ty`, import-linter architecture contracts, Biome, TypeScript, Playwright E2E.

## Tech Stack

- ⚡ [FastAPI](https://fastapi.tiangolo.com) (Python ≥ 3.14) with [SQLModel](https://sqlmodel.tiangolo.com), [Pydantic v2](https://docs.pydantic.dev), [Alembic](https://alembic.sqlalchemy.org), [PyJWT](https://pyjwt.readthedocs.io), [pwdlib](https://pwdlib.org) (Argon2 + Bcrypt), [Sentry](https://sentry.io), [emails](https://emails.readthedocs.io) + Jinja2 templates.
- 🚀 [React](https://react.dev) 19 + [TypeScript](https://www.typescriptlang.org) + [Vite](https://vitejs.dev) + [TanStack Router](https://tanstack.com/router) + [TanStack Query](https://tanstack.com/query) + [Tailwind CSS](https://tailwindcss.com) + [shadcn/ui](https://ui.shadcn.com); API client auto-generated from OpenAPI ([@hey-api/openapi-ts](https://heyapi.dev)).
- 🧪 [Pytest](https://pytest.org) + [Playwright](https://playwright.dev).
- 🐋 [Docker Compose](https://www.docker.com) with [Traefik](https://traefik.io) reverse proxy and automatic HTTPS.
- 📬 [Mailpit](https://mailpit.axllent.org) for local email testing.

## Quick Start (default SQLite, zero external dependencies)

```bash
# 1) Backend (Windows / Linux / macOS) — run from backend/
cd backend
cp .env.example .env               # local config (gitignored); edit secrets before deploying
uv sync                            # SQLite only; extras: --extra postgres / mysql / redis / all
uv run bash scripts/prestart.sh    # alembic upgrade head + idempotent seed (27 permissions + 3 roles + superuser)
uv run fastapi dev                 # http://localhost:8000 (Swagger at /docs)

# 2) Frontend — build output is served by FastAPI on the same origin
cd ../frontend
bun install
bun run build                      # → backend/app/frontend (deep links like /rbac/* work)

# 3) Login
#    admin@example.com / changethis  (FIRST_SUPERUSER* in backend/.env — MUST change before deploying)
```

- Local database file: `backend/database/app.db` (`DATABASE_URL=sqlite:///./database/app.db`, relative to `backend/`).
- Frontend dev mode with hot reload: `bun run dev` (Vite dev server on :5173, talks to the backend via CORS using `frontend/.env`).

## Multi-Database Switching

| Database | `DATABASE_URL` | Install |
| --- | --- | --- |
| SQLite (default) | `sqlite:///./database/app.db` | no extra deps |
| PostgreSQL | `postgresql://user:pass@host:5432/app` (or `postgres://` alias) | `uv sync --extra postgres` |
| MySQL / MariaDB | `mysql://user:pass@host:3306/app` (normalized to `mysql+pymysql://`, utf8mb4) | `uv sync --extra mysql` |
| Redis (optional acceleration/security) | `REDIS_URL=redis://host:6379/0` (auto-degrades when unset) | `uv sync --extra redis` |

Full configuration reference: [`backend/.env.example`](backend/.env.example).

## RBAC

- **Permission codes** — 27 system permissions (1 directory + 4 menus + 22 action codes), managed at `/rbac/permissions`.
- **Builtin roles** — `super_admin` (ALL), `admin` (DEPT_AND_BELOW), `user` (SELF, default for new users).
- **Role hierarchy** — single-parent inheritance with cycle protection.
- **Data scopes** — ALL / DEPT_AND_BELOW / DEPT / SELF / CUSTOM, applied to list queries.
- **Endpoints** — `/api/v1/roles`, `/permissions`, `/departments`, `/rbac/me` (menus + permissions), `/users/{id}/roles`.
- **Frontend pages** — `/rbac/roles`, `/rbac/permissions`, `/rbac/departments`, `/rbac/user-roles` with dynamic sidebar and button-level guards.

## Tests and Quality Gates

### Root-level feature tests (`tests/`)

Feature-oriented checks of the whole system — run from the repository root:

```bash
python tests/run.py                  # all features: backend + frontend + deploy
python tests/run.py backend          # auth / RBAC / data scope / compatibility contracts (real FastAPI app)
python tests/run.py frontend         # SPA build artefacts, deep-link delivery, generated client contract
python tests/run.py deploy           # env template, Compose, Dockerfile, scripts, repo layout & metadata
python tests/run.py --list           # list features
```

See [`tests/README.md`](tests/README.md) for the feature matrix and the **code-change ⇄ test-sync rule** (when a feature changes, update the corresponding feature tests in the same change).

### Backend implementation tests & gates (from `backend/`)

```bash
uv run pytest tests/                                      # unit + integration; multi-DB/Redis tests skip without services
uv run ruff check app tests && uv run ruff format app tests --check
uv run mypy app tests
uv run lint-imports                                       # 7 architecture contracts (design doc AC-DB-07)
uv run coverage run -m pytest tests -q && uv run coverage report   # total coverage ≥ 90%
```

### Frontend (from `frontend/`)

```bash
bun run lint && bun run build                             # Biome + tsc + vite, zero errors
bunx playwright test                                      # E2E (needs the Docker Compose stack or PLAYWRIGHT_BASE_URL)
```

Regenerate the API client after backend API changes: `bash backend/scripts/generate-client.sh`.

> Note: on some machines the full backend `pytest tests/` run can stall mid-suite (SQLite WAL contention between module-scoped `TestClient` runtimes). Running per directory (`uv run pytest tests/services tests/persistence tests/api ...`) is reliable.

## Deployment

All deployment assets live under [`backend/deploy/`](backend/deploy/) (details in [`backend/deploy/README.md`](backend/deploy/README.md)).

### Docker Compose (self-hosted)

```bash
cp backend/.env.example backend/.env    # then edit SECRET_KEY / FIRST_SUPERUSER* / POSTGRES_PASSWORD
cd backend/deploy
docker compose --env-file ../.env up -d            # default: SQLite volume, no external services
# optional profiles:
docker compose --env-file ../.env --profile postgres up -d
docker compose --env-file ../.env --profile redis up -d
docker compose --env-file ../.env --profile mailpit up -d
```

### Production (Traefik + Let's Encrypt)

```bash
cd backend/deploy
DOMAIN=example.com docker compose --env-file ../.env -f compose.yml -f compose.deploy.yml up -d
```

### Docker build notes

- Build context = repository root (compose `build.context: ../..`), Dockerfile = `backend/Dockerfile`.
- `.dockerignore` is Dockerfile-scoped: `backend/Dockerfile.dockerignore` (BuildKit reads `<Dockerfile>.dockerignore` next to the Dockerfile), so no deployment files live at the repository root.

## Project Structure

```
.
├── backend/                       # primary application directory
│   ├── app/                       # FastAPI app (Python 3.14)
│   │   ├── api/                   # routers + dependencies (no DB access)
│   │   ├── services/              # business logic (no DB access)
│   │   ├── domain/                # pure domain model: permissions, roles, data scopes
│   │   ├── repositories/          # ports (interfaces) + sql implementations
│   │   ├── persistence/           # provider SPI: sqlite / postgresql / mysql / kv
│   │   ├── cache/                 # optional Redis facilities (permission cache, denylist, rate limit)
│   │   ├── core/                  # config, security, exceptions
│   │   ├── schemas/               # API DTOs
│   │   ├── alembic/               # migrations
│   │   └── frontend/              # built frontend assets (generated)
│   ├── tests/                     # backend implementation tests (unit / integration)
│   ├── scripts/                   # prestart / test / lint / format / generate-client
│   ├── deploy/                    # deployment: compose*.yml + scripts/docker-e2e.sh + README
│   ├── database/                  # default SQLite data directory (app.db is gitignored)
│   ├── Dockerfile                 # multi-stage build (context = repo root)
│   ├── Dockerfile.dockerignore    # Dockerfile-scoped ignore file (BuildKit)
│   ├── .env.example               # configuration template (copy to backend/.env)
│   ├── pyproject.toml / uv.lock   # standalone uv project
│   └── alembic.ini
├── frontend/                      # standalone Bun project: React SPA (Vite build → backend/app/frontend)
│   ├── src/client/                # generated OpenAPI client (do not edit)
│   ├── src/routes/                # file-based routes (TanStack Router)
│   ├── tests/                     # Playwright E2E
│   ├── packages/react-email/      # React Email template sources (workspace package)
│   ├── package.json / bun.lock    # frontend's own Bun workspace manifest & lockfile
│   ├── .env                       # dev-server API target (bun run dev)
│   └── .env.production            # same-origin build (empty VITE_API_URL)
├── tests/                         # root-level feature tests (backend / frontend / deploy)
│   ├── run.py                     # feature runner: python tests/run.py [backend|frontend|deploy|all]
│   ├── backend/features/          # auth, RBAC roles/permissions/departments/user-roles, items, compat
│   ├── frontend/features/         # SPA delivery & generated-client contracts
│   └── deploy/features/           # env / compose / dockerfile / layout & docs contracts
├── README.md / README.zh-CN.md    # bilingual docs
├── CLAUDE.md / AGENTS.md          # AI-agent collaboration guides
├── CONTRIBUTING.md / SECURITY.md / LICENSE (MIT)
```

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Security issues: [`SECURITY.md`](SECURITY.md).

## License

Released under the MIT License — see [`LICENSE`](LICENSE).

Based on [full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) (MIT License), © Sebastián Ramírez and contributors.
