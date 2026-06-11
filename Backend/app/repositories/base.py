from typing import Generic, TypeVar, Type, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete
from app.core.database import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """
    All queries are automatically scoped to tenant_id.
    No endpoint can accidentally read or write another tenant's data.
    """

    def __init__(self, model: Type[ModelT], session: AsyncSession, tenant_id: str):
        self.model = model
        self.session = session
        self.tenant_id = tenant_id

    async def get_by_id(self, record_id: str) -> ModelT | None:
        result = await self.session.execute(
            select(self.model).where(
                self.model.id == record_id,
                self.model.tenant_id == self.tenant_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_all(self, limit: int = 100, offset: int = 0) -> list[ModelT]:
        result = await self.session.execute(
            select(self.model)
            .where(self.model.tenant_id == self.tenant_id)
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def create(self, **kwargs) -> ModelT:
        kwargs["tenant_id"] = self.tenant_id
        instance = self.model(**kwargs)
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def update_by_id(self, record_id: str, **kwargs) -> None:
        await self.session.execute(
            update(self.model)
            .where(self.model.id == record_id, self.model.tenant_id == self.tenant_id)
            .values(**kwargs)
        )

    async def delete_by_id(self, record_id: str) -> None:
        await self.session.execute(
            delete(self.model)
            .where(self.model.id == record_id, self.model.tenant_id == self.tenant_id)
        )

    async def count(self) -> int:
        from sqlalchemy import func
        result = await self.session.execute(
            select(func.count()).select_from(self.model).where(self.model.tenant_id == self.tenant_id)
        )
        return result.scalar_one()
