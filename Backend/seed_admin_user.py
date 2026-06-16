#!/usr/bin/env python3
"""
Seed a default admin user for the POA Title admin panel.

Usage:
    cd Backend
    source venv/bin/activate
    python seed_admin_user.py
"""
import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant

EMAIL    = "admin@yopmail.com"
PASSWORD = "Pass@123"
NAME     = "Admin"
ROLE     = "admin"


async def main():
    async with AsyncSessionLocal() as db:
        # Pick the first active tenant
        result = await db.execute(select(Tenant).where(Tenant.is_active == True).limit(1))
        tenant = result.scalar_one_or_none()
        if not tenant:
            print("❌  No active tenant found. Run 'python create_tables.py' first.")
            return

        # Skip if already exists
        existing = await db.execute(select(AdminUser).where(AdminUser.email == EMAIL))
        if existing.scalar_one_or_none():
            print(f"ℹ️   Admin user '{EMAIL}' already exists — skipping.")
            return

        user = AdminUser(
            tenant_id=tenant.id,
            email=EMAIL,
            hashed_password=hash_password(PASSWORD),
            name=NAME,
            role=ROLE,
        )
        db.add(user)
        await db.commit()

        print(f"✓  Admin user created:")
        print(f"   Email:  {EMAIL}")
        print(f"   Pass:   {PASSWORD}")
        print(f"   Role:   {ROLE}")
        print(f"   Tenant: {tenant.name}")


if __name__ == "__main__":
    asyncio.run(main())
