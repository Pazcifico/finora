"""Add saved reports, export history and atomic CSV import receipts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_reporting"
down_revision = "0003_planning"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ledger_imports",
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("row_count BETWEEN 1 AND 500"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "fingerprint"),
    )
    op.create_index(
        op.f("ix_ledger_imports_organization_id"),
        "ledger_imports",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "report_exports",
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("format", sa.String(length=4), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("filters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("format IN ('pdf','xlsx','csv')"),
        sa.CheckConstraint("status IN ('processing','generated','failed')"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_report_exports_organization_id"),
        "report_exports",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        "ix_report_exports_scope_time",
        "report_exports",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "saved_reports",
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("filters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "name"),
    )
    op.create_index(
        op.f("ix_saved_reports_organization_id"), "saved_reports", ["organization_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_saved_reports_organization_id"), table_name="saved_reports")
    op.drop_table("saved_reports")
    op.drop_index("ix_report_exports_scope_time", table_name="report_exports")
    op.drop_index(op.f("ix_report_exports_organization_id"), table_name="report_exports")
    op.drop_table("report_exports")
    op.drop_index(op.f("ix_ledger_imports_organization_id"), table_name="ledger_imports")
    op.drop_table("ledger_imports")
