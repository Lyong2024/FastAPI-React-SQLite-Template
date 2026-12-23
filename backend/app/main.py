from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import sentry_sdk
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
from app.core.exceptions import AppError
from app.persistence.runtime import build_runtime

FRONTEND_DIR = Path(__file__).parent / "frontend"


def custom_generate_unique_id(route: APIRoute) -> str:
    if route.tags:
        return f"{route.tags[0]}-{route.name}"
    return route.name


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """启动时构建 PersistenceRuntime 存入 app.state；关闭时释放（§3.5）。"""
    runtime = build_runtime(settings)
    _app.state.runtime = runtime
    try:
        yield
    finally:
        runtime.dispose()


if settings.SENTRY_DSN and settings.FASTAPI_ENV != "development":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True)

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_HOST],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)
app.frontend("/", directory=FRONTEND_DIR)


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str) -> FileResponse:
    """SPA 深链回退（规划文档 §9.2 / AC-FE-01）。

    `app.frontend()` 对未知路径返回 404；此处把非 API 的 GET 路径回退到
    `index.html`，支持 `/rbac/roles` 等前端路由刷新与深链。API 前缀与文档
    路径不参与回退（保持 404 语义）；存在的静态文件（如 /assets/* 之外的
    散件）优先直出。
    """
    from fastapi import HTTPException

    api_prefix = settings.API_V1_STR.strip("/")
    if (
        full_path == api_prefix
        or full_path.startswith(f"{api_prefix}/")
        or full_path in {"docs", "redoc", "openapi.json"}
    ):
        raise HTTPException(status_code=404, detail="Not Found")
    candidate = (FRONTEND_DIR / full_path).resolve()
    if candidate.is_file() and candidate.is_relative_to(FRONTEND_DIR.resolve()):
        return FileResponse(candidate)
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    raise HTTPException(status_code=404, detail="Not Found")


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """业务异常 → ``{"detail": str(exc)}`` + 类级 ``status_code``（规划文档 §6.3）。"""
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})
