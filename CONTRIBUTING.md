# Contributing

Thanks for your interest in improving this project!

## Setup

1. Install [uv](https://docs.astral.sh/uv/) (Python 3.14) and [Bun](https://bun.sh/).
2. Backend (from `backend/`):
   ```bash
   cd backend
   cp .env.example .env
   uv sync
   uv run bash scripts/prestart.sh
   ```
3. Frontend (from `frontend/`): `bun install`
4. Run: `uv run fastapi dev` in `backend/`, `bun run dev` in `frontend/` (or `bun run build` and open http://localhost:8000).

## Before You Submit

Run the full quality gate for everything you touched:

```bash
# 1) Root-level feature tests (all features, or a single one)
python tests/run.py                 # backend + frontend + deploy
python tests/run.py backend

# 2) Backend gates
cd backend
uv run ruff check app tests && uv run ruff format app tests --check
uv run mypy app tests
uv run lint-imports
uv run pytest tests/ -q          # or per-directory if the full run stalls (see below)
uv run coverage run -m pytest tests -q && uv run coverage report   # ≥ 90%

# 3) Frontend gates
cd ../frontend
bun run lint && bun run build
```

## Tests are part of the change

`tests/` (repository root) is the feature-level suite (backend / frontend / deploy). **Any behavioural change must update the matching feature tests in the same change** — the mapping table is in [`tests/README.md`](tests/README.md). A change that makes a feature test stale without updating it is incomplete.

- `tests/backend` — real FastAPI app (TestClient + temp SQLite): auth, RBAC, data scope, compatibility contracts.
- `tests/frontend` — SPA build artefacts, deep-link delivery, generated-client contract.
- `tests/deploy` — env template & `Settings` defaults, Compose, Dockerfile, scripts, repository layout & OSS metadata.

If you changed the backend API surface, regenerate the frontend client: `bash backend/scripts/generate-client.sh`.

## Known Flakiness

On some machines the full backend `pytest tests/` run stalls mid-suite (SQLite WAL contention between module-scoped `TestClient` runtimes in `backend/tests/conftest.py`). Per-directory runs are reliable: `uv run pytest tests/domain tests/services tests/persistence tests/api tests/repositories tests/crud`.

## Conventions

- Layering is enforced by import-linter contracts: `api → services → repositories → persistence`. Keep DB access out of `api/` and `services/`; see `backend/pyproject.toml`.
- Generated files (`frontend/src/client/`, `routeTree.gen.ts`, `backend/app/frontend/`, alembic versions) are regenerated, never hand-edited.
- Deployment assets live under `backend/deploy/` and `backend/Dockerfile*`; do not add compose/Docker/env files at the repository root.
- New database support = new `PersistenceProvider` subclass + registry entry; see `backend/README.md` (Persistence providers).
- Keep `backend/.env.example` in sync with any new `Settings` field.
- Local SQLite data lives in `backend/database/` (gitignored); never commit `*.db` files or a real `.env`.
