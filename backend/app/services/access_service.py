"""RBAC 聚合服务：权限码解析与 `/rbac/me` 数据聚合（规划文档 §4.3/§4.4/§5.3）。

- superuser 旁路：权限码返回全量系统目录码（不含 `"*"`），前端用 `isSuperuser` 判定。
- 普通用户：启用角色 → 父链闭包 → role_permission 权限码；可选走 PermissionCache。
- 数据范围解析委托 ``domain/data_scope.resolve_data_scope``。
- 菜单树裁剪委托 ``domain/rbac_policy.build_menu_tree``。
"""

from dataclasses import dataclass
from logging import getLogger
from uuid import UUID

from app.cache.permission_cache import PermissionCache
from app.domain.data_scope import DataScopeFilter, resolve_data_scope
from app.domain.entities import UserEntity
from app.domain.rbac_policy import MenuNode, build_menu_tree
from app.repositories.ports import UnitOfWork
from app.schemas import rbac as rbac_schemas

logger = getLogger(__name__)


@dataclass(frozen=True)
class MeAccess:
    """`GET /rbac/me` 聚合数据（路由层包装 `MeAccessPublic`）。"""

    roles: list[str]
    permissions: frozenset[str]
    data_scope: DataScopeFilter
    menus: list[rbac_schemas.MenuNode]


def get_permission_codes(uow: UnitOfWork, user: UserEntity) -> frozenset[str]:
    """解析用户有效权限码集合（superuser 返回全量系统目录码）。"""
    if user.is_superuser:
        return frozenset(p.code for p in uow.permissions.list())
    active_roles = [role for role in uow.users.get_roles(user.id) if role.is_active]
    if not active_roles:
        return frozenset()
    # 沿父链收集角色 id 闭包（RBAC1 继承），再一次性批量取权限码
    role_ids: set[UUID] = set()
    for role in active_roles:
        current: UUID | None = role.id
        while current is not None and current not in role_ids:
            role_ids.add(current)
            parent = uow.roles.get(current)
            current = parent.parent_id if parent is not None else None
    return frozenset(uow.roles.get_permission_codes_for_roles(sorted(role_ids)))


def _to_schema_menu_node(node: MenuNode) -> rbac_schemas.MenuNode:
    """domain MenuNode 递归转 schemas MenuNode。"""
    return rbac_schemas.MenuNode(
        code=node.code,
        name=node.name,
        path=node.path,
        component=node.component,
        icon=node.icon,
        sort_order=node.sort_order,
        children=[_to_schema_menu_node(child) for child in node.children],
    )


def get_me_access(
    uow: UnitOfWork, user: UserEntity, *, cache: PermissionCache | None = None
) -> MeAccess:
    """聚合 `/rbac/me`：角色 code、权限码、数据范围、菜单树。

    ``cache`` 非空时优先读缓存（epoch 一致即命中），未命中查 DB 并回填。
    """
    cache_key = str(user.id)
    epoch = cache.get_epoch() if cache is not None else 0
    if cache is not None:
        cached = cache.get(cache_key, epoch)
        if cached is not None:
            return MeAccess(
                roles=[str(r) for r in cached.get("roles", [])],
                permissions=frozenset(str(p) for p in cached.get("permissions", [])),
                data_scope=DataScopeFilter(
                    allow_all=bool(cached.get("allow_all", False)),
                    department_ids=frozenset(
                        UUID(d) for d in cached.get("department_ids", [])
                    ),
                    include_self=bool(cached.get("include_self", False)),
                ),
                menus=[
                    rbac_schemas.MenuNode.model_validate(m)
                    for m in cached.get("menus", [])
                ],
            )

    permissions = get_permission_codes(uow, user)
    active_roles = [role for role in uow.users.get_roles(user.id) if role.is_active]
    scope = resolve_data_scope(
        user,
        active_roles,
        lambda role_id: uow.roles.get_department_ids(role_id),
        lambda dept_id: uow.departments.descendant_ids(dept_id),
    )
    domain_menus = build_menu_tree(
        uow.permissions.list(), permissions, is_superuser=user.is_superuser
    )
    menus = [_to_schema_menu_node(node) for node in domain_menus]
    role_codes = [role.code for role in active_roles]

    if cache is not None:
        cache.set(
            cache_key,
            epoch,
            {
                "roles": role_codes,
                "permissions": sorted(permissions),
                "allow_all": scope.allow_all,
                "department_ids": [str(d) for d in scope.department_ids],
                "include_self": scope.include_self,
                "menus": [m.model_dump() for m in menus],
            },
        )
    return MeAccess(
        roles=role_codes,
        permissions=permissions,
        data_scope=scope,
        menus=menus,
    )


def bump_rbac_epoch(cache: PermissionCache | None) -> None:
    """RBAC 写操作 commit 后调用；``cache`` 为 None 时 no-op。"""
    if cache is not None:
        cache.bump_epoch()
