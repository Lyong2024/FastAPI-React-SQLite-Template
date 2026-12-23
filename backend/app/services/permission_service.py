"""权限目录服务：树、CRUD、结构校验（规划文档 §4.3/§6.1）。

- code 正则 ``CODE_PATTERN``；重复 → 409 ``Permission code already exists``。
- 层级规则：directory/menu 的父必须是 directory 或 menu；button 的父必须是
  menu 或 button；非法 → 400 ``Invalid permission hierarchy``。
- 系统权限结构（code/type/parent_id）禁改 → 400
  ``System permission structure cannot be modified``；自定义权限允许全字段迁移，
  重校层级与防环（``_no_cycle`` 沿父链回溯）。
- 写操作 commit 后 ``bump_rbac_epoch``。
"""

from dataclasses import replace
from datetime import UTC, datetime
from logging import getLogger
from uuid import UUID, uuid4

from app.cache.permission_cache import PermissionCache
from app.core.exceptions import ConflictError, NotFoundError, RuleViolationError
from app.domain.entities import PermissionEntity
from app.domain.permissions_catalog import CODE_PATTERN, PermissionType
from app.repositories.ports import UnitOfWork
from app.schemas.permission import PermissionCreate, PermissionNode, PermissionUpdate

logger = getLogger(__name__)

# 允许的父子类型组合（父类型 → 子类型集合）
_ALLOWED_PARENT_TYPES: dict[str, frozenset[str]] = {
    PermissionType.DIRECTORY.value: frozenset(
        {PermissionType.DIRECTORY.value, PermissionType.MENU.value}
    ),
    PermissionType.MENU.value: frozenset(
        {
            PermissionType.DIRECTORY.value,
            PermissionType.MENU.value,
            PermissionType.BUTTON.value,
        }
    ),
    # button 不能作为任何节点的父级
    PermissionType.BUTTON.value: frozenset(),
}


def _no_cycle(uow: UnitOfWork, permission_id: UUID, new_parent_id: UUID) -> bool:
    """沿新父链回溯，若遇到自身则成环（权限树防环，RBAC 域函数仅适配角色）。"""
    current: UUID | None = new_parent_id
    while current is not None:
        if current == permission_id:
            return False
        parent = uow.permissions.get(current)
        current = parent.parent_id if parent is not None else None
    return True


def list_permissions(uow: UnitOfWork) -> list[PermissionEntity]:
    """扁平列表（仓储按 sort_order, created_at 排序）。"""
    return uow.permissions.list()


def permission_tree(uow: UnitOfWork) -> list[PermissionNode]:
    """递归树；孤儿节点（父不存在）视为根，按 sort_order 升序。"""
    permissions = uow.permissions.list()
    by_id = {p.id: p for p in permissions}
    children_by_parent: dict[UUID | None, list[PermissionEntity]] = {}
    for p in permissions:
        children_by_parent.setdefault(p.parent_id, []).append(p)

    def to_node(p: PermissionEntity) -> PermissionNode:
        children = sorted(children_by_parent.get(p.id, ()), key=lambda c: c.sort_order)
        return PermissionNode(
            id=p.id,
            code=p.code,
            name=p.name,
            type=p.type,
            parent_id=p.parent_id,
            sort_order=p.sort_order,
            path=p.path,
            component=p.component,
            icon=p.icon,
            description=p.description,
            is_visible=p.is_visible,
            is_system=p.is_system,
            created_at=p.created_at,
            children=[to_node(c) for c in children],
        )

    roots = [p for p in permissions if p.parent_id is None or p.parent_id not in by_id]
    return sorted((to_node(p) for p in roots), key=lambda n: n.sort_order)


def _validate_code(uow: UnitOfWork, code: str, exclude_id: UUID | None) -> None:
    """code 正则校验 + 重复校验（排除自身）。"""
    if not CODE_PATTERN.match(code):
        raise RuleViolationError("Invalid permission code")
    existing = uow.permissions.get_by_code(code)
    if existing is not None and existing.id != exclude_id:
        raise ConflictError("Permission code already exists")


def _validate_type(value: str) -> None:
    try:
        PermissionType(value)
    except ValueError:
        raise RuleViolationError("Invalid permission type") from None


def _validate_hierarchy(
    uow: UnitOfWork, parent_id: UUID | None, node_type: str
) -> None:
    """父类型决定子类型合法性；父不存在 → 400。"""
    if parent_id is None:
        return
    parent = uow.permissions.get(parent_id)
    if parent is None:
        raise RuleViolationError("Parent permission not found")
    allowed = _ALLOWED_PARENT_TYPES.get(parent.type, frozenset())
    if node_type not in allowed:
        raise RuleViolationError("Invalid permission hierarchy")


def create_permission(
    uow: UnitOfWork, dto: PermissionCreate, *, cache: PermissionCache | None = None
) -> PermissionEntity:
    """创建自定义权限（``is_system=False``）。"""
    _validate_code(uow, dto.code, exclude_id=None)
    _validate_type(dto.type)
    _validate_hierarchy(uow, dto.parent_id, dto.type)
    permission = PermissionEntity(
        id=uuid4(),
        code=dto.code,
        name=dto.name,
        type=dto.type,
        parent_id=dto.parent_id,
        sort_order=dto.sort_order,
        path=dto.path,
        created_at=datetime.now(UTC),
        component=dto.component,
        icon=dto.icon,
        description=dto.description,
        is_visible=dto.is_visible,
        is_system=False,
    )
    permission = uow.permissions.add(permission)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
    return permission


def update_permission(
    uow: UnitOfWork,
    permission_id: UUID,
    dto: PermissionUpdate,
    *,
    cache: PermissionCache | None = None,
) -> PermissionEntity:
    """更新权限；系统权限结构禁改，自定义权限全字段可改（重校层级与防环）。"""
    permission = uow.permissions.get(permission_id)
    if permission is None:
        raise NotFoundError("Permission not found")
    fields = dto.model_dump(exclude_unset=True)
    if permission.is_system and (
        "code" in fields or "type" in fields or "parent_id" in fields
    ):
        raise RuleViolationError("System permission structure cannot be modified")
    new_type = dto.type if dto.type is not None else permission.type
    new_parent_id = dto.parent_id if "parent_id" in fields else permission.parent_id
    if dto.code is not None:
        _validate_code(uow, dto.code, exclude_id=permission.id)
    if dto.type is not None:
        _validate_type(dto.type)
    if "parent_id" in fields and new_parent_id != permission.parent_id:
        _validate_hierarchy(uow, new_parent_id, new_type)
        if new_parent_id is not None and not _no_cycle(
            uow, permission.id, new_parent_id
        ):
            raise RuleViolationError("Invalid permission hierarchy")
    # null 语义：parent_id=null 表示移至根；其余字段 null 视为「未传」不改
    changes: dict[str, object] = {
        k: v for k, v in fields.items() if v is not None or k == "parent_id"
    }
    updated = replace(permission, **changes)  # type: ignore[arg-type]
    uow.permissions.save(updated)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
    return updated


def delete_permission(
    uow: UnitOfWork, permission_id: UUID, *, cache: PermissionCache | None = None
) -> None:
    """删除权限；系统权限 → 400；存在子节点 → 409。"""
    permission = uow.permissions.get(permission_id)
    if permission is None:
        raise NotFoundError("Permission not found")
    if permission.is_system:
        raise RuleViolationError("System permissions cannot be deleted")
    if uow.permissions.count_children(permission.id) > 0:
        raise ConflictError("Permission has children")
    uow.permissions.delete(permission.id)
    uow.commit()
    if cache is not None:
        cache.bump_epoch()
