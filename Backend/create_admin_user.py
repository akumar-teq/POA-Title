#!/usr/bin/env python3
"""
Create an admin user for the POA Title admin panel.

Usage:
    cd Backend
    source venv/bin/activate
    python create_admin_user.py
"""
import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.admin_user import AdminUser
from app.models.tenant import Tenant


async def main():
    print("\n── POA Title — Create Admin User ──────────────────────")

    async with AsyncSessionLocal() as db:
        # List available tenants
        result = await db.execute(select(Tenant).where(Tenant.is_active == True))
        tenants = result.scalars().all()

        if not tenants:
            print("❌  No tenants found. Run 'python create_tables.py' first.")
            return

        if len(tenants) == 1:
            tenant = tenants[0]
            print(f"Tenant: {tenant.name} ({tenant.applega_firm_id})")
        else:
            print("\nAvailable tenants:")
            for i, t in enumerate(tenants, 1):
                print(f"  {i}. {t.name} ({t.applega_firm_id})")
            idx = int(input("Select tenant number: ")) - 1
            tenant = tenants[idx]

        print()
        email    = input("Email:    ").strip().lower()
        name     = input("Name:     ").strip()
        password = input("Password: ").strip()
        role     = input("Role [admin/viewer] (default: admin): ").strip() or "admin"

        # Check duplicate
        existing = await db.execute(select(AdminUser).where(AdminUser.email == email))
        if existing.scalar_one_or_none():
            print(f"\n❌  A user with email '{email}' already exists.")
            return

        user = AdminUser(
            tenant_id=tenant.id,
            email=email,
            hashed_password=hash_password(password),
            name=name,
            role=role,
        )
        db.add(user)
        await db.commit()

        print(f"\n✓  Admin user created successfully!")
        print(f"   Email:  {email}")
        print(f"   Name:   {name}")
        print(f"   Role:   {role}")
        print(f"   Tenant: {tenant.name}\n")


if __name__ == "__main__":
    asyncio.run(main())
