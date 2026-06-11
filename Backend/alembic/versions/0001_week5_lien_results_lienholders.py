"""week5: add lien_results and lienholders tables

Revision ID: 0001_week5
Revises:
Create Date: 2026-06-11
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_week5"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── lien_results ──────────────────────────────────────────────────────
    op.create_table(
        "lien_results",
        sa.Column("id",                sa.String(36),  primary_key=True),
        sa.Column("tenant_id",         sa.String(36),  sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("job_id",            sa.String(36),  sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type",     sa.String(50),  nullable=False, server_default="Deed of Trust"),
        sa.Column("pdf_path",          sa.String(500), nullable=True),
        sa.Column("grantor",           sa.String(500), nullable=False, server_default=""),
        sa.Column("grantee",           sa.String(500), nullable=False, server_default=""),
        sa.Column("lender",            sa.String(500), nullable=False, server_default=""),
        sa.Column("trustee",           sa.String(500), nullable=False, server_default=""),
        sa.Column("loan_amount",       sa.Float(),     nullable=False, server_default="0"),
        sa.Column("recording_date",    sa.String(20),  nullable=False, server_default=""),
        sa.Column("legal_description", sa.Text(),      nullable=False, server_default=""),
        sa.Column("lien_type",         sa.String(50),  nullable=False, server_default="Unknown"),
        sa.Column("instrument_number", sa.String(100), nullable=True),
        sa.Column("confidence",        sa.Float(),     nullable=False, server_default="0"),
        sa.Column("input_tokens",      sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("output_tokens",     sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("model_used",        sa.String(50),  nullable=True),
        sa.Column("raw_response",      sa.Text(),      nullable=True),
        sa.Column("created_at",        sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at",        sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )
    op.create_index("ix_lien_results_tenant_id", "lien_results", ["tenant_id"])
    op.create_index("ix_lien_results_job_id",    "lien_results", ["job_id"])
    op.create_index("ix_lien_results_tenant_job","lien_results", ["tenant_id", "job_id"])

    # ── lienholders ───────────────────────────────────────────────────────
    op.create_table(
        "lienholders",
        sa.Column("id",                   sa.String(36),  primary_key=True),
        sa.Column("tenant_id",            sa.String(36),  sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("job_id",               sa.String(36),  sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lienholder_name",      sa.String(500), nullable=False, server_default=""),
        sa.Column("lienholder_address",   sa.String(500), nullable=False, server_default=""),
        sa.Column("lender",               sa.String(500), nullable=False, server_default=""),
        sa.Column("trustee",              sa.String(500), nullable=False, server_default=""),
        sa.Column("loan_amount",          sa.Float(),     nullable=False, server_default="0"),
        sa.Column("recording_date",       sa.String(20),  nullable=False, server_default=""),
        sa.Column("legal_description",    sa.Text(),      nullable=True),
        sa.Column("instrument_number",    sa.String(100), nullable=True),
        sa.Column("lien_type",            sa.String(50),  nullable=False, server_default="Unknown"),
        sa.Column("send_letter",          sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("primary",              sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("vestee",               sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("applega_synced",       sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("applega_lienholder_id",sa.String(100), nullable=True),
        sa.Column("created_at",           sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at",           sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )
    op.create_index("ix_lienholders_tenant_id",  "lienholders", ["tenant_id"])
    op.create_index("ix_lienholders_job_id",     "lienholders", ["job_id"])
    op.create_index("ix_lienholders_tenant_job", "lienholders", ["tenant_id", "job_id"])


def downgrade() -> None:
    op.drop_table("lienholders")
    op.drop_table("lien_results")
