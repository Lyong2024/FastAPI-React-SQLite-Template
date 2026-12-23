"""数据权限范围解析（规划文档 §4.6、§15.3）。

纯函数：部门后代/角色自定义部门通过回调注入，不依赖仓储实现。
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from app.domain.entities import ItemEntity, RoleEntity, UserEntity


class DataScope(StrEnum):
    """数据范围枚举（存 String(20) 列，D-03）。"""

    ALL = "ALL"
    DEPT_AND_BELOW = "DEPT_AND_BELOW"
    DEPT = "DEPT"
    SELF = "SELF"
    CUSTOM = "CUSTOM"


@dataclass(frozen=True)
class DataScopeFilter:
    """行级数据过滤器：三者取 OR 语义。"""

    allow_all: bool
    department_ids: frozenset[UUID]
    include_self: bool


def resolve_data_scope(
    user: UserEntity,
    active_roles: Sequence[RoleEntity],
    get_role_department_ids: Callable[[UUID], Sequence[UUID]],
    get_descendant_ids: Callable[[UUID], Sequence[UUID]],
) -> DataScopeFilter:
    """按 §4.6 规则 1-5 解析用户数据范围。

    - 规则 1：`user.is_superuser` → allow_all。
    - 规则 2：`active_roles` 为空 → 空过滤器（角色 `is_active` 过滤由调用方完成）。
    - 规则 3：任一角色 `ALL` → allow_all（最宽优先，短路返回）。
    - 规则 4/5：其余按角色 `data_scope` 取并集（OR）：
      SELF→include_self；DEPT→用户部门；DEPT_AND_BELOW→用户部门及其全部后代
      （`get_descendant_ids` 应含自身，此处显式并入本部门以兜底）；
      CUSTOM→该角色 `role_department` 部门集合（不自动含子部门）。
    - 无部门的用户对 DEPT/DEPT_AND_BELOW 无贡献。
    - `data_scope` 非法字符串将抛 ValueError（数据完整性由服务层保证）。
    """
    if user.is_superuser:
        return DataScopeFilter(
            allow_all=True, department_ids=frozenset(), include_self=True
        )
    if not active_roles:
        return DataScopeFilter(
            allow_all=False, department_ids=frozenset(), include_self=False
        )

    department_ids: set[UUID] = set()
    include_self = False
    for role in active_roles:
        match DataScope(role.data_scope):
            case DataScope.ALL:
                return DataScopeFilter(
                    allow_all=True, department_ids=frozenset(), include_self=True
                )
            case DataScope.SELF:
                include_self = True
            case DataScope.DEPT:
                if user.department_id is not None:
                    department_ids.add(user.department_id)
            case DataScope.DEPT_AND_BELOW:
                if user.department_id is not None:
                    department_ids.add(user.department_id)
                    department_ids.update(get_descendant_ids(user.department_id))
            case DataScope.CUSTOM:
                department_ids.update(get_role_department_ids(role.id))
    return DataScopeFilter(
        allow_all=False,
        department_ids=frozenset(department_ids),
        include_self=include_self,
    )


def item_in_scope(
    scope_filter: DataScopeFilter, item: ItemEntity, user_id: UUID
) -> bool:
    """行级匹配：条目是否落在数据范围内（§4.6 过滤表达式）。"""
    if scope_filter.allow_all:
        return True
    if (
        item.department_id is not None
        and item.department_id in scope_filter.department_ids
    ):
        return True
    return scope_filter.include_self and item.owner_id == user_id
