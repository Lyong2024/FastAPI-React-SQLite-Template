# AGENTS.md

Full-stack FastAPI template + RBAC permission system. Python 3.14 / FastAPI backend (`backend/`), React 19 + Vite frontend (`frontend/`) built into `backend/app/frontend` and served by FastAPI on the same origin.

Historical planning docs (design / tasks / acceptance) are kept outside the repository in the gitignored `temp/docs/` — use them for context only; in-repo contracts live in this file and `tests/README.md`.

## Repository layout (backend-centric)

- `backend/` — the primary application directory. Everything backend-related lives here:
  - `backend/app/` — layered FastAPI app
  - `backend/tests/` — implementation-level tests (unit / integration)
  - `backend/scripts/` — `prestart.sh`, `test.sh`, `lint.sh`, `format.sh`, `tests-start.sh`, `generate-client.sh`
  - `backend/deploy/` — deployment: `compose.yml`, `compose.override.yml`, `compose.deploy.yml`, `scripts/docker-e2e.sh`, `README.md`
  - `backend/database/` — default SQLite data dir (`DATABASE_URL=sqlite:///./database/app.db`)
  - `backend/.env.example` (→ copy to `backend/.env`), `backend/pyproject.toml` + `backend/uv.lock` (standalone uv project), `backend/Dockerfile` + `backend/Dockerfile.dockerignore`, `backend/alembic.ini`
- `frontend/` — standalone Bun project (its own `package.json` / `bun.lock` / `node_modules`; `workspaces: ["packages/*"]` holds `frontend/packages/react-email` template sources). React SPA (Vite build → `backend/app/frontend`; `.env` for dev server, `.env.production` for same-origin build).
- `tests/` — **root-level feature tests** organised by feature: `tests/backend`, `tests/frontend`, `tests/deploy`; runner `tests/run.py`; see `tests/README.md`.
- Root is intentionally minimal and free of tooling manifests: READMEs, LICENSE, CLAUDE.md/AGENTS.md, CONTRIBUTING.md, SECURITY.md, `.gitignore`, plus the `backend/` `frontend/` `tests/` directories. No `package.json` / `bun.lock` / `node_modules` / `packages/` / `pyproject.toml` / `uv.lock` / compose / `.env*` / `docs/` files at the root.
- When adding files, keep them in the directory that owns them: backend/deploy stuff → `backend/`, JS/Bun tooling → `frontend/`, cross-stack feature tests → `tests/`.

## Commands

Backend (always from `backend/`):

- Install: `uv sync` (extras: `--extra postgres|mysql|redis|all`)
- Migrate + seed: `uv run bash scripts/prestart.sh`
- Dev server: `uv run fastapi dev` (http://localhost:8000)
- Implementation tests: `uv run pytest tests/` (multi-DB/Redis tests skip without external services)
- Quality: `uv run ruff check app tests && uv run ruff format app tests --check`, `uv run mypy app tests`, `uv run lint-imports`, `uv run coverage run -m pytest tests -q && uv run coverage report` (gate ≥ 90%)

Root-level feature tests (from the repository root; uses backend's venv through `uv run --project backend`):

- All features: `python tests/run.py`
- Single feature: `python tests/run.py backend` | `frontend` | `deploy` (multiple allowed; `--list` lists features)
- Raw pytest: `uv run --project backend pytest tests/backend -q`

Frontend (from `frontend/`):

- `bun install`, `bun run dev` (Vite :5173; backend on :8000), `bun run lint`, `bun run build` (→ `backend/app/frontend`)
- `bunx playwright test` (E2E; needs the Docker Compose stack or `PLAYWRIGHT_BASE_URL`)

Regenerate API client: `bash backend/scripts/generate-client.sh` (any cwd; writes `frontend/openapi.json` → `frontend/src/client`).

A change is done when:

1. the code it touched passes the backend gates (`ruff`, `mypy`, `lint-imports`, `pytest` + coverage ≥ 90%) and/or `bun run lint && bun run build` (frontend);
2. **the matching root-level feature tests are updated and `python tests/run.py all` is green.**

## Code-change ⇄ feature-test sync rule (mandatory)

Feature tests at `tests/` assert user journeys and delivery contracts. Any behavioural change must update the corresponding feature test in the same change:

| Change | Feature tests to update |
| --- | --- |
| Backend API (routes, guards, error texts, response fields) | `tests/backend/features/` (+ `backend/tests/`) |
| RBAC rules (permission catalog, builtin role matrix, data scope, hierarchy) | `tests/backend/features/test_rbac_*.py`, `test_items_data_scope.py` |
| Frontend build / routes / generated client | `tests/frontend/features/` |
| `backend/deploy/**`, `backend/Dockerfile*`, `backend/.env.example`, `backend/scripts/**` | `tests/deploy/features/` |
| Repo layout / OSS metadata files (README, LICENSE, CLAUDE.md, AGENTS.md, compose/env locations) | `tests/deploy/features/test_repo_layout.py` |

## Architecture contracts (enforced by `uv run lint-imports`)

- `app.api` must not import sqlalchemy / sqlmodel / drivers / `app.repositories.sql` / `app.persistence.sql`
- `app.services` same, plus `app.persistence`
- `app.domain` zero external dependencies
- `app.repositories.ports` no implementations, no upper layers
- `app.persistence`, `app.cache` no upper layers
- Only exception: `app.persistence.runtime -> app.repositories.sql.uow` (composition root)

A contract violation is fixed in the imports, never by editing the contract.

## Generated files — do not edit by hand

- `frontend/src/client/*` (openapi-ts), `frontend/src/routeTree.gen.ts` (TanStack Router plugin), `backend/app/frontend/*` (vite build), `backend/app/alembic/versions/*` (alembic), `frontend/openapi.json`.
- Regenerate instead: `bash backend/scripts/generate-client.sh`; `bun run build`; `alembic revision`.

## Gotchas

- Configuration file is **`backend/.env`** (copied from `backend/.env.example`); `Settings` resolves it by absolute path so it works from any cwd. Default DB: `sqlite:///./database/app.db` (relative to `backend/` when running from there).
- `SECRET_KEY` / `FIRST_SUPERUSER_PASSWORD` = `changethis` is refused outside development (`backend/app/core/config.py`).
- psycopg has no win_arm64 wheel: the `postgres` extra is skipped on ARM Windows by an environment marker; use SQLite or MySQL there.
- `DATABASE_URL` accepts `sqlite:` / `postgres:` / `postgresql:` / `mysql:` schemes; alias normalization lives in `backend/app/persistence/sql/provider.py`.
- Frontend deep links (`/rbac/*`) rely on the SPA fallback in `backend/app/main.py`; API/docs paths must stay 404. Production builds must not bake an API origin (`frontend/.env.production` keeps `VITE_API_URL` empty → same-origin relative requests); `frontend/.env` is for the Vite dev server only.
- Deployment files live under `backend/deploy/`; run compose from that directory with `--env-file ../.env`. Docker build context is the repo root and the Dockerfile-scoped ignore file is `backend/Dockerfile.dockerignore`.
- Tests: backend tests use a session-scoped tmp sqlite DB (`backend/tests/conftest.py`); root feature tests bootstrap their own tmp DB in `tests/conftest.py` and never touch `backend/database/app.db`. Full backend `pytest tests/` may stall mid-suite on some machines (SQLite WAL contention); per-directory runs are reliable.

## Adding a database

New `PersistenceProvider` subclass + registry entry (or a third-party plugin module listed in `DB_PROVIDER_PLUGINS`). See design doc §3.8 / §7.
