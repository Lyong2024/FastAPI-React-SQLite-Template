"""部门路由：树与 CRUD（规划文档 §6.1；全部 superuser）。

`/departments/tree` 必须先于 `/{department_id}` 声明，避免路径参数遮蔽。
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import UowDep, require_permission
from app.schemas.common import Message
from app.schemas.department import (
    DepartmentCreate,
    DepartmentPublic,
    DepartmentsPublic,
    DepartmentTreePublic,
    DepartmentUpdate,
)
from app.services import department_service

router = APIRouter(prefix="/departments", tags=["departments"])

_READ = [Depends(require_permission("department:read"))]
_CREATE = [Depends(require_permission("department:create"))]
_UPDATE = [Depends(require_permission("department:update"))]
_DELETE = [Depends(require_permission("department:delete"))]


@router.get("/", dependencies=_READ, response_model=DepartmentsPublic)
def read_departments(uow: UowDep) -> Any:
    """
    Retrieve departments (flat list).
    """
    departments = department_service.list_departments(uow)
    return DepartmentsPublic(
        data=[DepartmentPublic.model_validate(d) for d in departments],
        count=len(departments),
    )


@router.get("/tree", dependencies=_READ, response_model=DepartmentTreePublic)
def read_department_tree(uow: UowDep) -> Any:
    """
    Retrieve the department tree.
    """
    return DepartmentTreePublic(data=department_service.department_tree(uow))


@router.get("/{department_id}", dependencies=_READ, response_model=DepartmentPublic)
def read_department(department_id: uuid.UUID, uow: UowDep) -> Any:
    """
    Get a specific department by id.
    """
    return department_service.get_department(uow, department_id)


@router.post(
    "/",
    dependencies=_CREATE,
    status_code=201,
    response_model=DepartmentPublic,
)
def create_department(uow: UowDep, department_in: DepartmentCreate) -> Any:
    """
    Create new department.
    """
    return department_service.create_department(uow, department_in)


@router.patch("/{department_id}", dependencies=_UPDATE, response_model=DepartmentPublic)
def update_department(
    department_id: uuid.UUID, uow: UowDep, department_in: DepartmentUpdate
) -> Any:
    """
    Update a department.
    """
    return department_service.update_department(uow, department_id, department_in)


@router.delete("/{department_id}", dependencies=_DELETE, response_model=Message)
def delete_department(department_id: uuid.UUID, uow: UowDep) -> Any:
    """
    Delete a department.
    """
    department_service.delete_department(uow, department_id)
    return Message(message="Department deleted successfully")
