"""access_service 单测：权限码解析、父链继承、菜单裁剪、缓存路径。"""

from app.cache.permission_cache import PermissionCache
from app.schemas.role import RoleCreate
from app.services import access_service, role_service
from tests.services.conftest import FakeUnitOfWork, make_user


def _codes(seeded_uow: FakeUnitOfWork, email: str) -> frozenset[str]:
    user = seeded_uow.users.get_by_email(email)
    assert user is not None
    return access_service.get_permission_codes(seeded_uow, user)


def test_permission_codes_user_only_item(seeded_uow: FakeUnitOfWork) -> None:
    assert _codes(seeded_uow, "user@example.com") == frozenset(
        {"item:read", "item:create", "item:update", "item:delete"}
    )


def test_permission_codes_admin_matrix(seeded_uow: FakeUnitOfWork) -> None:
    codes = _codes(seeded_uow, "admin@example.com")
    assert len(codes) == 24
    assert "menu:role" in codes
    assert "item:read" in codes
    assert "permission:create" not in codes


def test_permission_codes_superuser_all(seeded_uow: FakeUnitOfWork) -> None:
    codes = _codes(seeded_uow, "super@example.com")
    assert len(codes) == 27
    assert "*" not in codes


def test_permission_codes_no_active_role(uow: FakeUnitOfWork) -> None:
    user = make_user(uow, "norole@example.com")
    assert access_service.get_permission_codes(uow, user) == frozenset()


def test_permission_codes_inherit_parent(seeded_uow: FakeUnitOfWork) -> None:
    admin_role = seeded_uow.roles.get_by_code("admin")
    assert admin_role is not None
    role_service.create_role(
        seeded_uow,
        RoleCreate(code="adminchild", name="C", parent_id=admin_role.id),
    )
    make_user(seeded_uow, "inh@example.com", role_codes=["adminchild"])
    assert _codes(seeded_uow, "inh@example.com") == _codes(
        seeded_uow, "admin@example.com"
    )


def test_me_access_user(seeded_uow: FakeUnitOfWork) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    access = access_service.get_me_access(seeded_uow, user)
    assert access.roles == ["user"]
    assert len(access.permissions) == 4
    assert access.data_scope.include_self is True
    # 仅持有 button 权限 → 菜单树为空
    assert access.menus == []


def test_me_access_admin_menu_tree(seeded_uow: FakeUnitOfWork) -> None:
    admin = seeded_uow.users.get_by_email("admin@example.com")
    assert admin is not None
    access = access_service.get_me_access(seeded_uow, admin)
    assert "admin" in access.roles
    menu_codes = [node.code for node in access.menus]
    assert menu_codes == ["dir:system"]
    child_codes = [node.code for node in access.menus[0].children]
    assert child_codes == [
        "menu:role",
        "menu:permission",
        "menu:department",
        "menu:user-grant",
    ]


def test_me_access_superuser_all_menus(seeded_uow: FakeUnitOfWork) -> None:
    superuser = seeded_uow.users.get_by_email("super@example.com")
    assert superuser is not None
    access = access_service.get_me_access(seeded_uow, superuser)
    assert access.data_scope.allow_all is True
    assert len(access.permissions) == 27
    assert [node.code for node in access.menus] == ["dir:system"]
    assert len(access.menus[0].children) == 4


def test_me_access_cache_hit_then_epoch_invalidate(
    seeded_uow: FakeUnitOfWork, permission_cache: PermissionCache
) -> None:
    user = seeded_uow.users.get_by_email("user@example.com")
    assert user is not None
    first = access_service.get_me_access(seeded_uow, user, cache=permission_cache)
    # 直接改角色权限，命中缓存应仍返回旧值
    role = seeded_uow.roles.get_by_code("user")
    permission = seeded_uow.permissions.get_by_code("item:read")
    assert role is not None and permission is not None
    role_service.set_role_permissions(seeded_uow, role.id, [permission.id])
    second = access_service.get_me_access(seeded_uow, user, cache=permission_cache)
    assert second.permissions == first.permissions
    assert second.menus == first.menus
    # epoch 失效后重新查库
    access_service.bump_rbac_epoch(permission_cache)
    third = access_service.get_me_access(seeded_uow, user, cache=permission_cache)
    assert third.permissions == frozenset({"item:read"})


def test_bump_rbac_epoch_none_noop() -> None:
    access_service.bump_rbac_epoch(None)
