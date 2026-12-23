"""部门服务：树、CRUD、物化路径维护（规划文档 §4.2/§6.1）。

- ``path`` 物化路径 ``/{root_id}/{...}/{self_id}/``；创建时生成，移动时
  在同一事务内 ``rewrite_subtree_paths`` 批量重写子树前缀。
- 移动防环：目标不得是自身或自身后代（``descendant_ids``），否则 400
  ``Cannot move department into its own subtree``。
- 删除保护：有子部门 → 409 ``Department has children``；有用户 → 409 ``Department has users``。
"""

from dataclasses import replace
from datetime import UTC, datetime
from logging import getLogger
from uuid import UUID, uuid4

from app.core.exceptions import ConflictError, NotFoundError, RuleViolationError
from app.domain.entities import DepartmentEntity
from app.domain.permissions_catalog import DEPARTMENT_CODE_PATTERN
from app.repositories.ports import UnitOfWork
from app.schemas.department import DepartmentCreate, DepartmentNode, DepartmentUpdate

logger = getLogger(__name__)


def list_departments(uow: UnitOfWork) -> list[DepartmentEntity]:
    """扁平列表（``GET /departments/``）。"""
    return uow.departments.list()


def department_tree(uow: UnitOfWork) -> list[DepartmentNode]:
    """递归树；孤儿节点（父不存在）视为根，按 sort_order 升序。"""
    departments = uow.departments.list()
    by_id = {d.id: d for d in departments}
    children_by_parent: dict[UUID | None, list[DepartmentEntity]] = {}
    for d in departments:
        children_by_parent.setdefault(d.parent_id, []).append(d)

    def to_node(d: DepartmentEntity) -> DepartmentNode:
        children = sorted(children_by_parent.get(d.id, ()), key=lambda c: c.sort_order)
        return DepartmentNode(
            id=d.id,
            name=d.name,
            code=d.code,
            parent_id=d.parent_id,
            path=d.path or "",
            sort_order=d.sort_order,
            is_active=d.is_active,
            created_at=d.created_at,
            children=[to_node(c) for c in children],
        )

    roots = [d for d in departments if d.parent_id is None or d.parent_id not in by_id]
    return sorted((to_node(d) for d in roots), key=lambda n: n.sort_order)


def get_department(uow: UnitOfWork, department_id: UUID) -> DepartmentEntity:
    """读取部门；不存在 → 404 ``Department not found``。"""
    department = uow.departments.get(department_id)
    if department is None:
        raise NotFoundError("Department not found")
    return department


def _validate_department_code(uow: UnitOfWork, code: str) -> None:
    """code 正则校验 + 重复校验。"""
    if not DEPARTMENT_CODE_PATTERN.match(code):
        raise RuleViolationError("Invalid department code")
    if uow.departments.get_by_code(code) is not None:
        raise ConflictError("Department code already exists")


def _compute_path(uow: UnitOfWork, parent_id: UUID | None, department_id: UUID) -> str:
    """``path = parent.path + f"{id}/"``；根部门 ``f"/{id}/"``。"""
    if parent_id is None:
        return f"/{department_id}/"
    parent = uow.departments.get(parent_id)
    if parent is None:
        raise NotFoundError("Department not found")
    return f"{parent.path or ''}{department_id}/"


def create_department(uow: UnitOfWork, dto: DepartmentCreate) -> DepartmentEntity:
    """创建部门并生成物化路径。"""
    _validate_department_code(uow, dto.code)
    if dto.parent_id is not None:
        get_department(uow, dto.parent_id)
    new_id = uuid4()
    department = DepartmentEntity(
        id=new_id,
        name=dto.name,
        code=dto.code,
        parent_id=dto.parent_id,
        path=_compute_path(uow, dto.parent_id, new_id),
        sort_order=dto.sort_order,
        created_at=datetime.now(UTC),
    )
    department = uow.departments.add(department)
    uow.commit()
    return department


def update_department(
    uow: UnitOfWork, department_id: UUID, dto: DepartmentUpdate
) -> DepartmentEntity:
    """更新部门；移动父级时同事务重写子树物化路径。"""
    department = get_department(uow, department_id)
    fields = dto.model_dump(exclude_unset=True)
    new_parent_id = dto.parent_id if "parent_id" in fields else department.parent_id
    if new_parent_id != department.parent_id:
        if new_parent_id is not None:
            get_department(uow, new_parent_id)
            descendants = set(uow.departments.descendant_ids(department_id))
            if new_parent_id == department_id or new_parent_id in descendants:
                raise RuleViolationError("Cannot move department into its own subtree")
        old_path = department.path or ""
        new_path = _compute_path(uow, new_parent_id, department_id)
        department = replace(department, parent_id=new_parent_id, path=new_path)
        uow.departments.save(department)
        # 先 flush 保证子树重写时路径变更已可见；rewrite_subtree_paths
        # 对「自身是否包含在旧前缀匹配内」幂等（重复写为同一 new_path）
        uow.flush()
        uow.departments.rewrite_subtree_paths(old_path, new_path)
    changes: dict[str, object] = {
        k: v for k, v in fields.items() if v is not None or k == "parent_id"
    }
    if new_parent_id != department.parent_id:
        changes.pop("parent_id", None)
        changes.pop("path", None)
    updated = replace(department, **changes)  # type: ignore[arg-type]
    uow.departments.save(updated)
    uow.commit()
    return updated


def delete_department(uow: UnitOfWork, department_id: UUID) -> None:
    """删除部门；子部门/用户保护 → 409。"""
    get_department(uow, department_id)
    if uow.departments.has_children(department_id):
        raise ConflictError("Department has children")
    if uow.departments.count_users(department_id) > 0:
        raise ConflictError("Department has users")
    uow.departments.delete(department_id)
    uow.commit()
