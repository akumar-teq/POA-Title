from fastapi import APIRouter
from sqlalchemy import text
from app.core.database import AsyncSessionLocal
from app.core.redis import get_redis
from app.core.config import get_settings
import time

router = APIRouter()
settings = get_settings()
_start_time = time.time()


@router.get("")
async def health_check():
    checks = {"database": "unknown", "redis": "unknown"}
    overall = "healthy"

    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "connected"
    except Exception as e:
        checks["database"] = f"error: {str(e)[:60]}"
        overall = "degraded"

    try:
        redis = await get_redis()
        await redis.ping()
        checks["redis"] = "connected"
    except Exception as e:
        checks["redis"] = f"error: {str(e)[:60]}"
        overall = "degraded"

    return {
        "status": overall,
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "uptime_seconds": round(time.time() - _start_time, 1),
        "checks": checks,
    }
