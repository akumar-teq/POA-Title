import enum
from sqlalchemy import String, Boolean, Integer, JSON, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, new_uuid


class TenantPlan(str, enum.Enum):
    STARTER = "STARTER"
    PROFESSIONAL = "PROFESSIONAL"
    ENTERPRISE = "ENTERPRISE"


class Tenant(Base, TimestampMixin):
    """
    Core tenant entity. Every firm using the platform is a Tenant.
    All data in the system is scoped to a tenant_id.
    """
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    firm_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    api_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    plan: Mapped[TenantPlan] = mapped_column(SAEnum(TenantPlan), default=TenantPlan.PROFESSIONAL, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    config: Mapped["TenantConfig | None"] = relationship("TenantConfig", back_populates="tenant", uselist=False, lazy="noload")
    users: Mapped[list["TenantUser"]] = relationship("TenantUser", back_populates="tenant", lazy="noload")
    jobs: Mapped[list["Job"]] = relationship("Job", back_populates="tenant", lazy="noload")
    audit_logs: Mapped[list["AuditLog"]] = relationship("AuditLog", back_populates="tenant", lazy="noload")

    def __repr__(self) -> str:
        return f"<Tenant {self.firm_id} — {self.name}>"


class TenantConfig(Base, TimestampMixin):
    """Per-tenant runtime configuration — billing rates, county preferences, feature flags."""
    __tablename__ = "tenant_configs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)

    price_per_search_cents: Mapped[int] = mapped_column(Integer, default=500, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    max_concurrent_jobs: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    allowed_counties: Mapped[list | None] = mapped_column(JSON, nullable=True)
    webhook_callback_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="config", lazy="noload")


class TenantUser(Base, TimestampMixin):
    """Admin users scoped to a specific tenant (for the admin panel)."""
    __tablename__ = "tenant_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="admin", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="users", lazy="noload")

    def __repr__(self) -> str:
        return f"<TenantUser {self.email} [{self.role}]>"
