"""数据范围测试：五模式、并集、空角色、item_in_scope（§4.6，AC-RBAC-07 领域部分）。"""

from collections.abc import Callable, Mapping, Sequence
from uuid import UUID, uuid4

import pytest

from app.domain.data_scope import (
    DataScope,
    DataScopeFilter,
    item_in_scope,
    resolve_data_scope,
)
from app.domain.entities import ItemEntity, RoleEntity, UserEntity


def make_user(
    department_id: UUID | None = None, is_superuser: bool = False
) -> UserEntity:
    return UserEntity(
        id=uuid4(),
        email="u@example.com",
        hashed_password="x",
        is_superuser=is_superuser,
        department_id=department_id,
    )


def make_role(data_scope: str, role_id: UUID | None = None) -> RoleEntity:
    rid = role_id or uuid4()
    return RoleEntity(id=rid, code=f"r-{rid}", name="r", data_scope=data_scope)


def make_item(owner_id: UUID, department_id: UUID | None = None) -> ItemEntity:
    return ItemEntity(
        id=uuid4(), title="t", owner_id=owner_id, department_id=department_id
    )


def custom_departments(
    mapping: Mapping[UUID, Sequence[UUID]],
) -> Callable[[UUID], Sequence[UUID]]:
    def get(role_id: UUID) -> Sequence[UUID]:
        return mapping.get(role_id, ())

    return get


def descendants(
    mapping: Mapping[UUID, Sequence[UUID]],
) -> Callable[[UUID], Sequence[UUID]]:
    def get(department_id: UUID) -> Sequence[UUID]:
        return mapping.get(department_id, ())

    return get


# ---- resolve_data_scope ----


def test_superuser_allow_all() -> None:
    user = make_user(is_superuser=True)
    result = resolve_data_scope(user, [], custom_departments({}), descendants({}))
    assert result == DataScopeFilter(
        allow_all=True, department_ids=frozenset(), include_self=True
    )


def test_no_active_roles_empty_filter() -> None:
    result = resolve_data_scope(
        make_user(), [], custom_departments({}), descendants({})
    )
    assert result == DataScopeFilter(
        allow_all=False, department_ids=frozenset(), include_self=False
    )


def test_scope_all_short_circuits() -> None:
    result = resolve_data_scope(
        make_user(), [make_role("ALL")], custom_departments({}), descendants({})
    )
    assert result.allow_all and result.include_self
    assert result.department_ids == frozenset()


def test_scope_self() -> None:
    result = resolve_data_scope(
        make_user(), [make_role("SELF")], custom_departments({}), descendants({})
    )
    assert not result.allow_all
    assert result.include_self
    assert result.department_ids == frozenset()


def test_scope_dept_with_and_without_department() -> None:
    dept = uuid4()
    with_dept = resolve_data_scope(
        make_user(department_id=dept),
        [make_role("DEPT")],
        custom_departments({}),
        descendants({}),
    )
    assert with_dept.department_ids == frozenset({dept})
    assert not with_dept.include_self

    no_dept = resolve_data_scope(
        make_user(), [make_role("DEPT")], custom_departments({}), descendants({})
    )
    assert no_dept.department_ids == frozenset()
    assert not no_dept.include_self


def test_scope_dept_and_below_includes_self_and_descendants() -> None:
    dept, child = uuid4(), uuid4()
    # get_descendant_ids 含自身
    result = resolve_data_scope(
        make_user(department_id=dept),
        [make_role("DEPT_AND_BELOW")],
        custom_departments({}),
        descendants({dept: [dept, child]}),
    )
    assert result.department_ids == frozenset({dept, child})

    # 回调只返回后代（不含自身）时，部门自身仍被并入
    result2 = resolve_data_scope(
        make_user(department_id=dept),
        [make_role("DEPT_AND_BELOW")],
        custom_departments({}),
        descendants({dept: [child]}),
    )
    assert result2.department_ids == frozenset({dept, child})

    # 无部门 → 无贡献
    result3 = resolve_data_scope(
        make_user(),
        [make_role("DEPT_AND_BELOW")],
        custom_departments({}),
        descendants({}),
    )
    assert result3.department_ids == frozenset()


def test_scope_custom_uses_role_departments() -> None:
    role = make_role("CUSTOM")
    marketing = uuid4()
    result = resolve_data_scope(
        make_user(), [role], custom_departments({role.id: [marketing]}), descendants({})
    )
    assert result.department_ids == frozenset({marketing})
    assert not result.include_self


def test_all_wins_over_other_roles() -> None:
    roles = [make_role("SELF"), make_role("ALL")]
    result = resolve_data_scope(
        make_user(), roles, custom_departments({}), descendants({})
    )
    assert result.allow_all


def test_multiple_roles_union() -> None:
    dept_a, dept_b = uuid4(), uuid4()
    role_dept = make_role("CUSTOM")
    roles = [make_role("DEPT"), role_dept]
    result = resolve_data_scope(
        make_user(department_id=dept_a),
        roles,
        custom_departments({role_dept.id: [dept_b]}),
        descendants({}),
    )
    assert result.department_ids == frozenset({dept_a, dept_b})


def test_invalid_data_scope_raises() -> None:
    with pytest.raises(ValueError):
        resolve_data_scope(
            make_user(), [make_role("BOGUS")], custom_departments({}), descendants({})
        )


def test_data_scope_enum_values() -> None:
    assert [scope.value for scope in DataScope] == [
        "ALL",
        "DEPT_AND_BELOW",
        "DEPT",
        "SELF",
        "CUSTOM",
    ]


# ---- item_in_scope ----


def test_item_in_scope_allow_all() -> None:
    scope = DataScopeFilter(
        allow_all=True, department_ids=frozenset(), include_self=False
    )
    assert item_in_scope(scope, make_item(uuid4()), uuid4())


def test_item_in_scope_department_match() -> None:
    dept = uuid4()
    scope = DataScopeFilter(
        allow_all=False, department_ids=frozenset({dept}), include_self=False
    )
    assert item_in_scope(scope, make_item(uuid4(), department_id=dept), uuid4())
    assert not item_in_scope(scope, make_item(uuid4(), department_id=uuid4()), uuid4())
    assert not item_in_scope(scope, make_item(uuid4()), uuid4())  # 无部门


def test_item_in_scope_owner_match() -> None:
    owner = uuid4()
    scope = DataScopeFilter(
        allow_all=False, department_ids=frozenset(), include_self=True
    )
    assert item_in_scope(scope, make_item(owner), owner)
    assert not item_in_scope(scope, make_item(uuid4()), owner)


def test_item_in_scope_empty_filter() -> None:
    scope = DataScopeFilter(
        allow_all=False, department_ids=frozenset(), include_self=False
    )
    assert not item_in_scope(scope, make_item(uuid4(), department_id=uuid4()), uuid4())
