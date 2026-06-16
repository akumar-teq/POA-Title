import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey
from app.models.base import Base


class AdminUser(Base):
    __tablename__ = "admin_users"

    id              = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id       = Column(String, ForeignKey("tenants.id"), nullable=False, index=True)
    email           = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    name            = Column(String, nullable=False)
    role            = Column(String, default="admin")   # admin | viewer
    is_active       = Column(Boolean, default=True)
    last_login_at   = Column(DateTime(timezone=True), nullable=True)
    created_at      = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
