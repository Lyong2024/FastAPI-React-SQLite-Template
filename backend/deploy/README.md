# Deployment — Docker Compose (backend/deploy)

All deployment assets live here (nothing deployment-related sits at the repository root).

| File | Purpose |
| --- | --- |
| `compose.yml` | Base stack: Traefik proxy, `backend` (SQLite by default with volume `app-data:/app/backend/database`), optional profiles `postgres` (Postgres 18 + Adminer), `redis`, `mailpit`. |
| `compose.override.yml` | Auto-merged for local dev: published ports (80/8090/8080/8000/8025/1025/9323), `fastapi dev`, `develop.watch`, Playwright service, htmlcov mount. |
| `compose.deploy.yml` | Production overrides: HTTPS via Traefik + Let's Encrypt, `restart: always`. |
| `scripts/docker-e2e.sh` | Build the stack and run the backend test suite inside the `backend` container (wraps `scripts/tests-start.sh`). |

## Build context & ignore file

- Compose sets `build.context: ../..` (repository root) and `dockerfile: backend/Dockerfile`; relative paths are resolved from this directory (`backend/deploy/`).
- The Dockerfile-scoped ignore file is `backend/Dockerfile.dockerignore` (BuildKit reads `<Dockerfile>.dockerignore` next to the Dockerfile), so no `.dockerignore` is needed at the repository root.

## Environment file

Secrets and variables are interpolated from `backend/.env`:

```bash
cp backend/.env.example backend/.env    # edit SECRET_KEY / FIRST_SUPERUSER* / POSTGRES_PASSWORD (from repository root, or ../.env from here)
```

`docker compose` resolves the default project directory to this folder, so always pass `--env-file ../.env`:

```bash
cd backend/deploy
docker compose --env-file ../.env up -d
```

## Common commands (from `backend/deploy/`)

```bash
# Default: SQLite only (no external services), http://localhost:8000
docker compose --env-file ../.env up -d

# Enable optional profiles
docker compose --env-file ../.env --profile postgres up -d
docker compose --env-file ../.env --profile redis up -d
docker compose --env-file ../.env --profile mailpit up -d

# When using postgres set DATABASE_URL for the backend container, e.g. in backend/.env:
#   DATABASE_URL=postgresql://postgres:${POSTGRES_PASSWORD}@db:5432/app
# When using redis:
#   REDIS_URL=redis://redis:6379/0

# Production (Traefik + Let's Encrypt)
DOMAIN=example.com docker compose --env-file ../.env -f compose.yml -f compose.deploy.yml up -d

# Run backend tests inside the compose stack
bash scripts/docker-e2e.sh
```

## Notes

- Default container SQLite path: `sqlite:////app/backend/database/app.db` (volume `app-data`).
- `backend` container runs `alembic upgrade head` + seed through `scripts/prestart.sh` (call it via `docker compose run --rm backend bash scripts/prestart.sh` on first boot if needed).
- The local (non-Docker) workflow is documented in [`../../README.md`](../../README.md).
