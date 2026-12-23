from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from pydantic.networks import EmailStr

from app.api.deps import get_current_active_superuser
from app.schemas.common import Message
from app.utils import generate_test_email, send_email

router = APIRouter(prefix="/utils", tags=["utils"])


@router.post(
    "/test-email/",
    dependencies=[Depends(get_current_active_superuser)],
    status_code=201,
)
def test_email(email_to: EmailStr) -> Message:
    """
    Test emails.
    """
    email_data = generate_test_email(email_to=email_to)
    send_email(
        email_to=email_to,
        subject=email_data.subject,
        html_content=email_data.html_content,
    )
    return Message(message="Test email sent")


@router.get("/health-check/")
async def health_check() -> bool:
    return True


class DatabaseHealthModel(BaseModel):
    """`/utils/health/` 的数据库健康字段（§3.7）。"""

    provider: str
    healthy: bool
    latency_ms: float


class CacheHealthModel(BaseModel):
    """`/utils/health/` 的缓存健康字段（Redis 为可选设施）。"""

    enabled: bool
    provider: str
    healthy: bool


class HealthResponse(BaseModel):
    """`/utils/health/` 响应：status=ok|degraded（DB 不健康仍 HTTP 200）。"""

    status: str
    database: DatabaseHealthModel
    cache: CacheHealthModel


@router.get("/health/")
def health(request: Request) -> HealthResponse:
    """公开健康检查：聚合数据库与 KV 状态（AC-DB-08）。"""
    runtime = request.app.state.runtime
    health_state = runtime.health()
    return HealthResponse(
        status=health_state.status,
        database=DatabaseHealthModel(
            provider=health_state.database.provider,
            healthy=health_state.database.healthy,
            latency_ms=health_state.database.latency_ms,
        ),
        cache=CacheHealthModel(
            enabled=health_state.cache.enabled,
            provider=health_state.cache.provider,
            healthy=health_state.cache.healthy,
        ),
    )
