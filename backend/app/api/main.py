from fastapi import APIRouter

from app.api.routes import (
    departments,
    items,
    login,
    permissions,
    private,
    rbac,
    roles,
    users,
    utils,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)
api_router.include_router(roles.router)
api_router.include_router(permissions.router)
api_router.include_router(departments.router)
api_router.include_router(rbac.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
