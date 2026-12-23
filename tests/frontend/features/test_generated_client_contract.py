"""Frontend feature tests: generated API client, routes & same-origin bundle contract."""

from __future__ import annotations

from pathlib import Path


def test_generated_sdk_exposes_rbac_services_and_put_verbs(
    frontend_dir: Path, frontend_build: None
) -> None:
    """openapi-ts 生成的 SDK 含 RBAC 服务；三个全量替换端点使用 PUT。"""
    sdk = (frontend_dir / "src" / "client" / "sdk.gen.ts").read_text(encoding="utf-8")

    for service in (
        "RolesService",
        "PermissionsService",
        "DepartmentsService",
        "RbacService",
        "UsersService",
    ):
        assert f"class {service}" in sdk, f"missing generated service: {service}"

    for method in (
        "readRoles",
        "createRole",
        "updateRolePermissions",
        "updateRoleDataScope",
        "readPermissionTree",
        "createDepartment",
        "readDepartmentTree",
        "readMe",
        "readUserRoles",
        "updateUserRoles",
    ):
        assert f"public static {method}" in sdk, f"missing SDK method: {method}"

    for method in ("updateRolePermissions", "updateRoleDataScope", "updateUserRoles"):
        start = sdk.index(f"public static {method}")
        snippet = sdk[start : start + 400]
        assert ".put<" in snippet, f"{method} must call HTTP PUT"


def test_route_tree_contains_rbac_pages(frontend_dir: Path) -> None:
    """TanStack Router 生成的 routeTree 含 4 个 RBAC 页面路由。"""
    tree = (frontend_dir / "src" / "routeTree.gen.ts").read_text(encoding="utf-8")
    for path in (
        "/rbac/roles",
        "/rbac/permissions",
        "/rbac/departments",
        "/rbac/user-roles",
    ):
        assert path in tree, f"routeTree.gen.ts missing route: {path}"


def test_permissions_hook_contract(frontend_dir: Path) -> None:
    """usePermissions hook 提供动态菜单与按钮级鉴权所需 API。"""
    hook = (frontend_dir / "src" / "hooks" / "usePermissions.ts").read_text(
        encoding="utf-8"
    )
    for name in ("usePermissions", "meQueryOptions", "hasPermission", "invalidateMe"):
        assert name in hook


def test_production_bundle_is_same_origin(
    backend_dir: Path, frontend_build: None
) -> None:
    """生产构建不固化绝对 API 源（由 .env.production 置空 VITE_API_URL 保证同源）。"""
    assets_dir = backend_dir / "app" / "frontend" / "assets"
    js_files = list(assets_dir.glob("*.js"))
    assert js_files, "no built JS assets found"
    leaked = [
        f.name
        for f in js_files
        if "localhost:8000" in f.read_text(encoding="utf-8", errors="ignore")
    ]
    assert not leaked, f"hard-coded API origin leaked into production bundle: {leaked}"
