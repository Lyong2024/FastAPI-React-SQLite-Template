"""RBAC 纯函数策略：权限闭包、继承防环、菜单树裁剪（规划文档 §4.3、§4.5）。

不依赖仓储实现：角色与权限数据通过回调/序列参数注入。
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from uuid import UUID

from app.domain.entities import PermissionEntity, RoleEntity
from app.domain.permissions_catalog import PermissionType


@dataclass(frozen=True)
class MenuNode:
    """侧边栏菜单节点（§4.3 输出结构）。"""

    code: str
    name: str
    path: str | None
    component: str | None
    icon: str | None
    sort_order: int
    children: tuple[MenuNode, ...] = ()


def collect_effective_permission_ids(
    role_id: UUID,
    get_role: Callable[[UUID], RoleEntity | None],
    get_permission_ids: Callable[[UUID], Sequence[UUID]],
    max_depth: int = 32,
) -> frozenset[UUID]:
    """沿单父链向上闭包计算角色有效权限 id 集合（RBAC1，§4.5）。

    - `visited` 防环（兜底）；深度上限 `max_depth`（超限停止，不再向上）。
    - 角色不存在（`get_role` 返回 None）时仅返回已收集到的权限。
    """
    effective: set[UUID] = set()
    visited: set[UUID] = set()
    current: UUID | None = role_id
    depth = 0
    while current is not None and depth < max_depth:
        if current in visited:
            break
        visited.add(current)
        effective.update(get_permission_ids(current))
        role = get_role(current)
        current = role.parent_id if role is not None else None
        depth += 1
    return frozenset(effective)


def validate_parent_change(
    role_id: UUID,
    new_parent_id: UUID | None,
    get_role: Callable[[UUID], RoleEntity | None],
) -> bool:
    """校验把 `role_id` 的父角色改为 `new_parent_id` 是否合法（§4.5 防环）。

    新父为自身 → False；沿新父向上回溯遇到自身 → False；
    新父链自身已含环（异常数据）→ False；否则 True。
    """
    seen: set[UUID] = {role_id}
    ancestor: UUID | None = new_parent_id
    while ancestor is not None:
        if ancestor in seen:
            return False
        seen.add(ancestor)
        role = get_role(ancestor)
        ancestor = role.parent_id if role is not None else None
    return True


def role_has_permission(
    role_id: UUID,
    code: str,
    get_role: Callable[[UUID], RoleEntity | None],
    get_permission_ids: Callable[[UUID], Sequence[UUID]],
    resolve_code: Callable[[UUID], str | None],
    max_depth: int = 32,
) -> bool:
    """判断角色（含父链继承）是否持有权限码 `code`。"""
    permission_ids = collect_effective_permission_ids(
        role_id, get_role, get_permission_ids, max_depth
    )
    return any(resolve_code(permission_id) == code for permission_id in permission_ids)


# 参与菜单树裁剪的节点类型（button 不参与侧边栏菜单）
_MENU_NODE_TYPES: frozenset[str] = frozenset(
    {PermissionType.DIRECTORY.value, PermissionType.MENU.value}
)


def build_menu_tree(
    permissions: Sequence[PermissionEntity],
    held_codes: frozenset[str],
    is_superuser: bool = False,
) -> list[MenuNode]:
    """按 §4.3 可见性规则把权限目录裁剪为侧边栏菜单树。

    - 仅输出 directory/menu 节点（button 不参与菜单）。
    - 可见性 = 自身 `is_visible` 且（superuser 或 持该节点 code 或 存在可见后代节点 code，
      后代含 button 节点——button 不参与输出但参与可见性判定）。
    - `is_visible=false` 的节点不返回（鉴权不受影响）。
    - 结果按 `sort_order` 升序；无任何权限的普通用户返回空列表。
    """
    # 可见性判定使用全量节点（含 button）；输出仅 directory/menu
    children_by_parent: dict[UUID | None, list[PermissionEntity]] = {}
    for node in permissions:
        children_by_parent.setdefault(node.parent_id, []).append(node)

    def is_visible(node: PermissionEntity) -> bool:
        if not node.is_visible:
            return False
        if is_superuser or node.code in held_codes:
            return True
        return any(is_visible(child) for child in children_by_parent.get(node.id, ()))

    def to_menu_node(node: PermissionEntity) -> MenuNode:
        children = tuple(
            sorted(
                (
                    to_menu_node(child)
                    for child in children_by_parent.get(node.id, ())
                    if child.type in _MENU_NODE_TYPES and is_visible(child)
                ),
                key=lambda child: child.sort_order,
            )
        )
        return MenuNode(
            code=node.code,
            name=node.name,
            path=node.path,
            component=node.component,
            icon=node.icon,
            sort_order=node.sort_order,
            children=children,
        )

    roots = [
        root
        for root in children_by_parent.get(None, ())
        if root.type in _MENU_NODE_TYPES and is_visible(root)
    ]
    return sorted(
        (to_menu_node(root) for root in roots), key=lambda node: node.sort_order
    )
