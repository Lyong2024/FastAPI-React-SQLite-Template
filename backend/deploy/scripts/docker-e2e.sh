#!/usr/bin/env bash
# 用 Docker Compose 起完整栈并在容器内跑后端测试（等价于模板的 scripts/test.sh）。
# 用法：bash backend/deploy/scripts/docker-e2e.sh [pytest 参数...]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$(cd "$DEPLOY_DIR/.." && pwd)"
ENV_FILE="$BACKEND_DIR/.env"

cd "$DEPLOY_DIR"
COMPOSE=(docker compose --env-file "$ENV_FILE")

"${COMPOSE[@]}" build
"${COMPOSE[@]}" down -v --remove-orphans
"${COMPOSE[@]}" run --rm backend bash scripts/prestart.sh
"${COMPOSE[@]}" up -d
"${COMPOSE[@]}" exec -T backend bash scripts/tests-start.sh "$@"
"${COMPOSE[@]}" down -v --remove-orphans
