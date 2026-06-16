import json
from dataclasses import dataclass
from fastapi import Request, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.database import get_db, AsyncSessionLocal
from app.core.redis import get_redis
from app.core.config import get_settings
from loguru import logger

settings = get_settings()

# Only these prefixes require an x-api-key (machine-to-machine from Applega CRM)
_API_KEY_REQUIRED_PREFIXES = ("/api/v1/webhook", "/api/v1/email")

TENANT_CACHE_TTL = 300  # 5 minutes


@dataclass
class TenantContext:
    id: str
    firm_id: str
    name: str
    plan: str
    is_active: bool


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Resolves tenant on every request via API key header.
    Caches tenant lookup in Redis for TENANT_CACHE_TTL seconds.
    Injects TenantContext into request.state.tenant.
    """

    async def dispatch(self, request: Request, call_next):
        # Let CORS preflight pass through — no API key needed for OPTIONS
        if request.method == "OPTIONS":
            return await call_next(request)

        # Only webhook/email routes need an x-api-key; everything else (JWT admin, health, docs) passes through
        if not request.url.path.startswith(_API_KEY_REQUIRED_PREFIXES):
            return await call_next(request)

        api_key = request.headers.get(settings.api_key_header) or request.headers.get("x-api-key")

        if not api_key:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"success": False, "message": "Missing API key. Provide via x-api-key header."},
            )

        tenant = await self._resolve_tenant(api_key)

        if not tenant:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"success": False, "message": "Invalid or inactive API key."},
            )

        request.state.tenant = tenant
        logger.debug(f"Tenant resolved | firm_id={tenant.firm_id} | path={request.url.path}")
        return await call_next(request)

    async def _resolve_tenant(self, api_key: str) -> TenantContext | None:
        cache_key = f"tenant:apikey:{api_key}"

        try:
            redis = await get_redis()
            cached = await redis.get(cache_key)
            if cached:
                data = json.loads(cached)
                return TenantContext(**data)
        except Exception as e:
            logger.warning(f"Redis cache miss for tenant lookup | error={e}")

        try:
            from app.models.tenant import Tenant
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(Tenant).where(Tenant.api_key == api_key, Tenant.is_active == True)
                )
                tenant_row = result.scalar_one_or_none()

            if not tenant_row:
                return None

            tenant = TenantContext(
                id=tenant_row.id,
                firm_id=tenant_row.firm_id,
                name=tenant_row.name,
                plan=tenant_row.plan,
                is_active=tenant_row.is_active,
            )

            try:
                redis = await get_redis()
                await redis.setex(cache_key, TENANT_CACHE_TTL, json.dumps(tenant.__dict__))
            except Exception:
                pass

            return tenant

        except Exception as e:
            logger.error(f"Tenant DB lookup failed | error={e}")
            return None


def get_current_tenant(request: Request) -> TenantContext:
    """FastAPI dependency — injects resolved TenantContext into any endpoint."""
    tenant: TenantContext | None = getattr(request.state, "tenant", None)
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tenant context not resolved. Ensure API key is valid.",
        )
    return tenant
