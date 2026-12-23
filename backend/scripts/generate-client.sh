#!/usr/bin/env bash
# 从后端 OpenAPI 重新生成前端 TypeScript 客户端（frontend/src/client）。
# 可在任意目录执行：bash backend/scripts/generate-client.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$BACKEND_DIR/.." && pwd)"
FRONTEND_DIR="$REPO_ROOT/frontend"

cd "$BACKEND_DIR"
FASTAPI_ENV=development uv run python -c "import app.main; import json; print(json.dumps(app.main.app.openapi()))" > "$FRONTEND_DIR/openapi.json"

cd "$FRONTEND_DIR"
bun run generate-client
bun run lint
