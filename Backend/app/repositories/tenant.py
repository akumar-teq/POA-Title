from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.tenant import Tenant, TenantConfig


class TenantRepository:
    """Not tenant-scoped — used for onboarding and super-admin operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_api_key(self, api_key: str) -> Tenant | None:
        result = await self.session.execute(
            select(Tenant).where(Tenant.api_key == api_key, Tenant.is_active == True)
        )
        return result.scalar_one_or_none()

    async def get_by_firm_id(self, firm_id: str) -> Tenant | None:
        result = await self.session.execute(
            select(Tenant).where(Tenant.firm_id == firm_id)
        )
        return result.scalar_one_or_none()

    async def get_config(self, tenant_id: str) -> TenantConfig | None:
        result = await self.session.execute(
            select(TenantConfig).where(TenantConfig.tenant_id == tenant_id)
        )
        return result.scalar_one_or_none()

    async def create_tenant(self, firm_id: str, name: str, api_key: str, plan: str = "PROFESSIONAL") -> Tenant:
        tenant = Tenant(firm_id=firm_id, name=name, api_key=api_key, plan=plan)
        self.session.add(tenant)
        await self.session.flush()
        config = TenantConfig(tenant_id=tenant.id)
        self.session.add(config)
        await self.session.flush()
        return tenant
