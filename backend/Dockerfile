# 构建上下文 = 仓库根目录（见 backend/deploy/compose*.yml 的 build.context）
# 忽略规则位于同目录的 Dockerfile.dockerignore（BuildKit 的 Dockerfile 专属忽略文件）
# ---------------------------------------------------------------------------

FROM oven/bun:1 AS frontend-build

# `frontend/` is a standalone Bun project (its own package.json / bun.lock / node_modules;
# its `packages/*` workspace holds the React Email template sources).
WORKDIR /app/frontend

COPY frontend/package.json frontend/bun.lock ./
COPY frontend/packages ./packages

RUN bun install

COPY ./frontend ./

ARG VITE_API_URL=

RUN bun run build


FROM python:3.14

ENV PYTHONUNBUFFERED=1

# Install uv
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#installing-uv
COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /uvx /bin/

# Compile bytecode + copy cache
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app/backend

# Place executables in the environment at the front of the path
ENV PATH="/app/backend/.venv/bin:$PATH"

# 1) Install third-party dependencies only (cached layer; backend 是独立 uv 项目)
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=backend/uv.lock,target=uv.lock \
    --mount=type=bind,source=backend/pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-project --extra all

# 2) Copy application source and the built frontend
COPY ./backend/scripts ./scripts
COPY ./backend/alembic.ini ./
COPY ./backend/app ./app
COPY --from=frontend-build /app/backend/app/frontend ./app/frontend

# 3) Install the project itself
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=backend/uv.lock,target=uv.lock \
    --mount=type=bind,source=backend/pyproject.toml,target=pyproject.toml \
    uv sync --frozen --extra all

CMD ["fastapi", "run", "--workers", "4"]
