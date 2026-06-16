"""
Admin panel authentication — email + password → JWT.
Replaces the old API-key gate for human admin users.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import verify_password, create_access_token, decode_access_token
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant
from app.core.tenant import TenantContext

router = APIRouter()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# ── Dependency used by admin + cms endpoints ──────────────────────────────────

async def get_current_admin(
    token: str       = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> TenantContext:
    """Validate JWT and return a TenantContext for the admin's tenant."""
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_result = await db.execute(
        select(AdminUser).where(
            AdminUser.id == payload.get("sub"),
            AdminUser.is_active == True,
        )
    )
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    tenant_result = await db.execute(
        select(Tenant).where(Tenant.id == user.tenant_id)
    )
    tenant = tenant_result.scalar_one_or_none()
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Tenant not found")

    return TenantContext(
        id=tenant.id,
        firm_id=tenant.applega_firm_id,
        name=tenant.name,
        plan=tenant.plan,
        is_active=tenant.is_active,
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/login")
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """Email + password → JWT access token."""
    result = await db.execute(
        select(AdminUser).where(
            AdminUser.email == form_data.username.lower().strip(),
            AdminUser.is_active == True,
        )
    )
    user = result.scalar_one_or_none()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()

    token = create_access_token({
        "sub":       user.id,
        "tenant_id": user.tenant_id,
        "email":     user.email,
        "name":      user.name,
        "role":      user.role,
    })

    return {
        "success": True,
        "data": {
            "access_token": token,
            "token_type":   "bearer",
            "user": {
                "id":    user.id,
                "email": user.email,
                "name":  user.name,
                "role":  user.role,
            },
        },
    }


@router.get("/me")
async def get_me(
    token: str       = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
):
    """Return currently logged-in admin user info."""
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    result = await db.execute(
        select(AdminUser).where(AdminUser.id == payload.get("sub"))
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    return {
        "success": True,
        "data": {
            "id":            user.id,
            "email":         user.email,
            "name":          user.name,
            "role":          user.role,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        },
    }
