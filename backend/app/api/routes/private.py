"""私有路由（开发环境专用）：快速创建用户并绑定默认角色（规划文档 D-07）。"""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import UowDep
from app.schemas.user import UserCreate, UserPublic
from app.services import user_service

router = APIRouter(tags=["private"], prefix="/private")


class PrivateUserCreate(BaseModel):
    email: str
    password: str
    full_name: str | None = None
    is_verified: bool = False


@router.post("/users/", response_model=UserPublic)
def create_user(user_in: PrivateUserCreate, uow: UowDep) -> Any:
    """
    Create a new user.
    """
    user = user_service.create_user(
        uow,
        UserCreate(
            email=user_in.email,
            password=user_in.password,
            full_name=user_in.full_name,
        ),
    )
    return user
