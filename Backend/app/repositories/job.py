from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.job import Job, JobStatus
from app.repositories.base import BaseRepository


class JobRepository(BaseRepository[Job]):

    def __init__(self, session: AsyncSession, tenant_id: str):
        super().__init__(Job, session, tenant_id)

    async def get_by_reference_id(self, reference_id: str) -> Job | None:
        result = await self.session.execute(
            select(Job).where(
                Job.reference_id == reference_id,
                Job.tenant_id == self.tenant_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_file_number(self, file_number: str) -> list[Job]:
        result = await self.session.execute(
            select(Job).where(
                Job.file_number == file_number,
                Job.tenant_id == self.tenant_id,
            )
        )
        return list(result.scalars().all())

    async def get_active_by_matter_id(self, matter_id: str) -> Job | None:
        """Returns an existing job for matter_id that is NOT failed — used for duplicate detection."""
        result = await self.session.execute(
            select(Job).where(
                Job.matter_id == matter_id,
                Job.tenant_id == self.tenant_id,
                Job.status.notin_([JobStatus.FAILED]),
            ).order_by(Job.queued_at.desc()).limit(1)
        )
        return result.scalar_one_or_none()

    async def get_by_status(self, status: JobStatus, limit: int = 50) -> list[Job]:
        result = await self.session.execute(
            select(Job)
            .where(Job.status == status, Job.tenant_id == self.tenant_id)
            .order_by(Job.queued_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())
