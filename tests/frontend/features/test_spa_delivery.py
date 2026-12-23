"""Frontend feature tests: built SPA artifacts & same-origin delivery."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from tests.conftest import API_V1

SPA_ROUTES = (
    "/",
    "/login",
    "/rbac/roles",
    "/rbac/permissions",
    "/rbac/departments",
    "/rbac/user-roles",
)


def test_build_artifacts_exist_with_referenced_assets(
    backend_dir: Path, frontend_build: None
) -> None:
    """`bun run build` 产物位于 backend/app/frontend，且 index.html 引用的资源存在。"""
    dist = backend_dir / "app" / "frontend"
    index = dist / "index.html"
    assert index.is_file(), "backend/app/frontend/index.html is missing"
    html = index.read_text(encoding="utf-8")

    asset_refs = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
    assert asset_refs, "index.html should reference hashed /assets/* files"
    for ref in asset_refs:
        assert (dist / ref.lstrip("/")).is_file(), f"missing asset: {ref}"
    assert (dist / "assets").is_dir()


def test_spa_deep_links_served_by_fastapi(
    app_client: Any, frontend_build: None
) -> None:
    """FastAPI 同源托管：所有前端路由（含 /rbac/* 深链）返回 index.html；API 404 不受影响。"""
    for route in SPA_ROUTES:
        response = app_client.get(route)
        assert response.status_code == 200, f"{route} -> {response.status_code}"
        assert "text/html" in response.headers.get("content-type", "")
        assert 'id="root"' in response.text

    api_missing = app_client.get(f"{API_V1}/this-route-does-not-exist")
    assert api_missing.status_code == 404
