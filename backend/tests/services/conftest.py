"""服务层测试夹具：内存 Fake 仓储与 Fake/Broken KV 客户端。

``repositories/sql/**`` 尚未实现（S3 Wave 3 交付），本批测试全部使用
Fake 仓储验证服务层业务规则；KV 使用内存 Fake 与 Broken 两种实现。
"""

from collections.abc import Sequence
from dataclasses import replace
from types import TracebackType
from uuid import UUID, uuid4

import pytest

from app.cache.denylist import TokenDenylist
from app.cache.permission_cache import PermissionCache
from app.cache.rate_limit import LoginRateLimiter
from app.domain.builtin_roles import BUILTIN_ROLES
from app.domain.data_scope import DataScopeFilter
from app.domain.entities import (
    DepartmentEntity,
    ItemEntity,
    PermissionEntity,
    RoleEntity,
    UserEntity,
)
from app.domain.permissions_catalog import SYSTEM_PERMISSIONS
from app.persistence.kv.base import KVUnavailableError
from app.repositories.ports import UnitOfWork

# 类体内 `list` 方法名会遮蔽内建 `list`（mypy valid-type），故以模块级别名引用。
_UserList = list[UserEntity]
_RoleList = list[RoleEntity]
_PermissionList = list[PermissionEntity]
_DepartmentList = list[DepartmentEntity]
_ItemList = list[ItemEntity]
_UUIDList = list[UUID]


class FakeUserRepository:
    def __init__(self) -> None:
        self.users: dict[UUID, UserEntity] = {}
        self.user_roles: dict[UUID, list[UUID]] = {}
        self.roles_ref: dict[UUID, RoleEntity] = {}

    def get(self, user_id: UUID) -> UserEntity | None:
        return self.users.get(user_id)

    def get_by_email(self, email: str) -> UserEntity | None:
        return next((u for u in self.users.values() if u.email == email), None)

    def list(
        self,
        *,
        skip: int,
        limit: int,
        q: str | None = None,
        department_id: UUID | None = None,
    ) -> tuple[_UserList, int]:
        items = list(self.users.values())
        if q is not None:
            needle = q.lower()
            items = [
                u
                for u in items
                if needle in u.email.lower()
                or (u.full_name is not None and needle in u.full_name.lower())
            ]
        if department_id is not None:
            items = [u for u in items if u.department_id == department_id]
        total = len(items)
        return items[skip : skip + limit], total

    def add(self, user: UserEntity) -> UserEntity:
        self.users[user.id] = user
        return user

    def save(self, user: UserEntity) -> UserEntity:
        self.users[user.id] = user
        return user

    def delete(self, user_id: UUID) -> None:
        self.users.pop(user_id, None)
        self.user_roles.pop(user_id, None)

    def get_roles(self, user_id: UUID) -> _RoleList:
        return [self.roles_ref[rid] for rid in self.user_roles.get(user_id, [])]

    def get_role_ids(self, user_id: UUID) -> _UUIDList:
        return list(self.user_roles.get(user_id, []))

    def set_roles(self, user_id: UUID, role_ids: Sequence[UUID]) -> None:
        self.user_roles[user_id] = list(role_ids)


class FakeRoleRepository:
    def __init__(self) -> None:
        self.roles: dict[UUID, RoleEntity] = {}
        self.role_permissions: dict[UUID, list[UUID]] = {}
        self.role_departments: dict[UUID, list[UUID]] = {}
        self.permissions_ref: dict[UUID, PermissionEntity] = {}
        self.users_ref: dict[UUID, list[UUID]] = {}

    def get(self, role_id: UUID) -> RoleEntity | None:
        return self.roles.get(role_id)

    def get_by_code(self, code: str) -> RoleEntity | None:
        return next((r for r in self.roles.values() if r.code == code), None)

    def list(
        self, *, skip: int, limit: int, q: str | None = None
    ) -> tuple[_RoleList, int]:
        items = list(self.roles.values())
        if q is not None:
            needle = q.lower()
            items = [
                r for r in items if needle in r.code.lower() or needle in r.name.lower()
            ]
        return items[skip : skip + limit], len(items)

    def add(self, role: RoleEntity) -> RoleEntity:
        self.roles[role.id] = role
        return role

    def save(self, role: RoleEntity) -> RoleEntity:
        self.roles[role.id] = role
        return role

    def delete(self, role_id: UUID) -> None:
        self.roles.pop(role_id, None)
        self.role_permissions.pop(role_id, None)
        self.role_departments.pop(role_id, None)

    def get_permission_ids(self, role_id: UUID) -> _UUIDList:
        return list(self.role_permissions.get(role_id, []))

    def set_permissions(self, role_id: UUID, permission_ids: Sequence[UUID]) -> None:
        self.role_permissions[role_id] = list(permission_ids)

    def get_department_ids(self, role_id: UUID) -> _UUIDList:
        return list(self.role_departments.get(role_id, []))

    def set_departments(self, role_id: UUID, department_ids: Sequence[UUID]) -> None:
        self.role_departments[role_id] = list(department_ids)

    def list_children(self, role_id: UUID) -> _RoleList:
        return [r for r in self.roles.values() if r.parent_id == role_id]

    def count_users(self, role_id: UUID) -> int:
        return sum(1 for rids in self.users_ref.values() if role_id in rids)

    def get_permission_codes_for_roles(self, role_ids: Sequence[UUID]) -> set[str]:
        permission_ids: set[UUID] = set()
        for rid in role_ids:
            permission_ids.update(self.role_permissions.get(rid, []))
        return {
            self.permissions_ref[pid].code
            for pid in permission_ids
            if pid in self.permissions_ref
        }


class FakePermissionRepository:
    def __init__(self) -> None:
        self.permissions: dict[UUID, PermissionEntity] = {}

    def get(self, permission_id: UUID) -> PermissionEntity | None:
        return self.permissions.get(permission_id)

    def get_by_code(self, code: str) -> PermissionEntity | None:
        return next((p for p in self.permissions.values() if p.code == code), None)

    def list(self) -> _PermissionList:
        return sorted(self.permissions.values(), key=lambda p: (p.sort_order, p.id))

    def add(self, permission: PermissionEntity) -> PermissionEntity:
        self.permissions[permission.id] = permission
        return permission

    def save(self, permission: PermissionEntity) -> PermissionEntity:
        self.permissions[permission.id] = permission
        return permission

    def delete(self, permission_id: UUID) -> None:
        self.permissions.pop(permission_id, None)

    def list_children(self, permission_id: UUID) -> _PermissionList:
        return [p for p in self.permissions.values() if p.parent_id == permission_id]

    def count_children(self, permission_id: UUID) -> int:
        return len(self.list_children(permission_id))


class FakeDepartmentRepository:
    def __init__(self) -> None:
        self.departments: dict[UUID, DepartmentEntity] = {}
        self.users_ref: FakeUserRepository | None = None

    def get(self, department_id: UUID) -> DepartmentEntity | None:
        return self.departments.get(department_id)

    def get_by_code(self, code: str) -> DepartmentEntity | None:
        return next((d for d in self.departments.values() if d.code == code), None)

    def list(self) -> _DepartmentList:
        return sorted(self.departments.values(), key=lambda d: d.sort_order)

    def add(self, department: DepartmentEntity) -> DepartmentEntity:
        self.departments[department.id] = department
        return department

    def save(self, department: DepartmentEntity) -> DepartmentEntity:
        self.departments[department.id] = department
        return department

    def delete(self, department_id: UUID) -> None:
        self.departments.pop(department_id, None)

    def list_children(self, department_id: UUID) -> _DepartmentList:
        return [d for d in self.departments.values() if d.parent_id == department_id]

    def descendant_ids(self, department_id: UUID) -> _UUIDList:
        result: list[UUID] = []
        stack = [department_id]
        while stack:
            current = stack.pop()
            for child in self.list_children(current):
                if child.id not in result:
                    result.append(child.id)
                    stack.append(child.id)
        return result

    def count_users(self, department_id: UUID) -> int:
        if self.users_ref is None:
            return 0
        return sum(
            1
            for user in self.users_ref.users.values()
            if user.department_id == department_id
        )

    def has_children(self, department_id: UUID) -> bool:
        return len(self.list_children(department_id)) > 0

    def rewrite_subtree_paths(self, old_prefix: str, new_prefix: str) -> int:
        count = 0
        for department in self.departments.values():
            path = department.path
            if path is not None and path.startswith(old_prefix):
                self.departments[department.id] = replace(
                    department, path=new_prefix + path[len(old_prefix) :]
                )
                count += 1
        return count


class FakeItemRepository:
    def __init__(self) -> None:
        self.items: dict[UUID, ItemEntity] = {}

    def get(self, item_id: UUID) -> ItemEntity | None:
        return self.items.get(item_id)

    def list(
        self,
        *,
        scope: DataScopeFilter,
        viewer_id: UUID | None,
        skip: int,
        limit: int,
        is_superuser: bool,
    ) -> tuple[_ItemList, int]:
        if is_superuser or scope.allow_all:
            items = list(self.items.values())
        else:

            def match(item: ItemEntity) -> bool:
                if (
                    item.department_id is not None
                    and item.department_id in scope.department_ids
                ):
                    return True
                return scope.include_self and item.owner_id == viewer_id

            items = [item for item in self.items.values() if match(item)]
        total = len(items)
        return items[skip : skip + limit], total

    def add(self, item: ItemEntity) -> ItemEntity:
        self.items[item.id] = item
        return item

    def save(self, item: ItemEntity) -> ItemEntity:
        self.items[item.id] = item
        return item

    def delete(self, item_id: UUID) -> None:
        self.items.pop(item_id, None)

    def count_by_department(self, department_id: UUID) -> int:
        return sum(
            1 for item in self.items.values() if item.department_id == department_id
        )


class FakeUnitOfWork(UnitOfWork):
    """实现 UnitOfWork 协议的内存工作单元（协议结构校验 + 测试注入点）。"""

    def __init__(self) -> None:
        self.users = FakeUserRepository()
        self.roles = FakeRoleRepository()
        self.permissions = FakePermissionRepository()
        self.departments = FakeDepartmentRepository()
        self.items = FakeItemRepository()
        self.commits = 0
        # 交叉引用：角色权限码解析、用户计数、角色继承
        self.roles.users_ref = self.users.user_roles
        self.roles.permissions_ref = self.permissions.permissions
        self.users.roles_ref = self.roles.roles
        self.departments.users_ref = self.users

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        pass

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass

    def __enter__(self) -> UnitOfWork:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        pass


class FakeKVClient:
    """内存 KV：字符串值 + 可选 TTL（TTL 仅记录，不模拟过期）。"""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        self.store[key] = value

    def delete(self, key: str) -> None:
        self.store.pop(key, None)

    def incr(self, key: str) -> int | None:
        current = int(self.store.get(key, "0")) + 1
        self.store[key] = str(current)
        return current

    def expire(self, key: str, ttl: int) -> bool:
        return key in self.store

    def ttl(self, key: str) -> int:
        return -1 if key in self.store else -2

    def exists(self, key: str) -> bool:
        return key in self.store

    def ping(self) -> bool:
        return True

    def close(self) -> None:
        pass


class BrokenKVClient:
    """所有方法抛 ``KVUnavailableError``，验证缓存设施降级路径。"""

    def get(self, key: str) -> str | None:
        raise KVUnavailableError("broken")

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        raise KVUnavailableError("broken")

    def delete(self, key: str) -> None:
        raise KVUnavailableError("broken")

    def incr(self, key: str) -> int | None:
        raise KVUnavailableError("broken")

    def expire(self, key: str, ttl: int) -> bool:
        raise KVUnavailableError("broken")

    def ttl(self, key: str) -> int:
        raise KVUnavailableError("broken")

    def exists(self, key: str) -> bool:
        raise KVUnavailableError("broken")

    def ping(self) -> bool:
        raise KVUnavailableError("broken")

    def close(self) -> None:
        pass


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


@pytest.fixture
def kv() -> FakeKVClient:
    return FakeKVClient()


@pytest.fixture
def denylist(kv: FakeKVClient) -> TokenDenylist:
    return TokenDenylist(kv)


@pytest.fixture
def rate_limiter(kv: FakeKVClient) -> LoginRateLimiter:
    return LoginRateLimiter(kv, enabled=True, max_attempts=3, window_seconds=60)


@pytest.fixture
def permission_cache(kv: FakeKVClient) -> PermissionCache:
    return PermissionCache(kv, enabled=True, ttl_seconds=300)


def seed_permissions(uow: FakeUnitOfWork) -> dict[str, UUID]:
    """按系统目录创建 27 条权限，返回 code → id 映射。"""
    code_to_id: dict[str, UUID] = {}
    for spec in SYSTEM_PERMISSIONS:
        parent_id = code_to_id.get(spec.parent_code) if spec.parent_code else None
        entity = uow.permissions.add(
            PermissionEntity(
                id=uuid4(),
                code=spec.code,
                name=spec.name,
                type=spec.type.value,
                parent_id=parent_id,
                sort_order=spec.sort_order,
                path=spec.path,
                component=spec.component,
                icon=spec.icon,
                description=spec.description,
                is_system=True,
            )
        )
        code_to_id[entity.code] = entity.id
    return code_to_id


def seed_builtin_roles(
    uow: FakeUnitOfWork, code_to_permission_id: dict[str, UUID]
) -> dict[str, UUID]:
    """创建 3 个内置角色并授予默认矩阵，返回 code → id 映射。"""
    code_to_id: dict[str, UUID] = {}
    for spec in BUILTIN_ROLES:
        parent_id = code_to_id.get(spec.parent_code) if spec.parent_code else None
        role = uow.roles.add(
            RoleEntity(
                id=uuid4(),
                code=spec.code,
                name=spec.name,
                description=spec.description,
                data_scope=spec.data_scope,
                parent_id=parent_id,
                is_system=True,
            )
        )
        uow.roles.set_permissions(
            role.id,
            [code_to_permission_id[code] for code in sorted(spec.permission_codes)],
        )
        code_to_id[role.code] = role.id
    return code_to_id


def make_user(
    uow: FakeUnitOfWork,
    email: str,
    *,
    is_superuser: bool = False,
    department_id: UUID | None = None,
    role_codes: Sequence[str] = (),
    token_version: int = 0,
) -> UserEntity:
    """创建用户并绑定角色（角色须已存在）。"""
    user = uow.users.add(
        UserEntity(
            id=uuid4(),
            email=email,
            hashed_password="x" * 32,
            is_superuser=is_superuser,
            department_id=department_id,
            token_version=token_version,
        )
    )
    role_ids: list[UUID] = []
    for code in role_codes:
        role = uow.roles.get_by_code(code)
        if role is not None:
            role_ids.append(role.id)
    uow.users.set_roles(user.id, role_ids)
    return user


def make_department(
    uow: FakeUnitOfWork,
    code: str,
    *,
    parent: DepartmentEntity | None = None,
    sort_order: int = 0,
) -> DepartmentEntity:
    """创建部门（含物化路径）。"""
    department_id = uuid4()
    path = f"{parent.path or ''}{department_id}/" if parent else f"/{department_id}/"
    return uow.departments.add(
        DepartmentEntity(
            id=department_id,
            name=code.upper(),
            code=code,
            parent_id=parent.id if parent else None,
            path=path,
            sort_order=sort_order,
        )
    )


def make_item(
    uow: FakeUnitOfWork,
    owner: UserEntity,
    *,
    department_id: UUID | None = None,
    title: str = "item",
) -> ItemEntity:
    """创建条目。"""
    return uow.items.add(
        ItemEntity(
            id=uuid4(),
            title=title,
            owner_id=owner.id,
            department_id=department_id,
        )
    )


@pytest.fixture
def seeded_uow(uow: FakeUnitOfWork) -> FakeUnitOfWork:
    """预置系统权限目录 + 内置角色 + user/admin/super_admin 三个用户。"""
    code_to_permission_id = seed_permissions(uow)
    seed_builtin_roles(uow, code_to_permission_id)
    make_user(uow, "user@example.com", role_codes=["user"])
    make_user(uow, "admin@example.com", role_codes=["admin"])
    make_user(uow, "super@example.com", is_superuser=True, role_codes=["super_admin"])
    return uow
