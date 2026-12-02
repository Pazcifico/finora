from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.finance_models import Owned
from app.planning_models import Budget

# Import the earlier reporting sources into Alembic's shared metadata.
_planning_metadata = Budget.metadata


class SavedReport(Owned, Base):
    __tablename__ = "saved_reports"
    __table_args__ = (UniqueConstraint("organization_id", "name"),)

    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    filters: Mapped[dict[str, object]] = mapped_column(JSONB)


class ReportExport(Owned, Base):
    __tablename__ = "report_exports"
    __table_args__ = (
        CheckConstraint("format IN ('pdf','xlsx','csv')"),
        CheckConstraint("status IN ('processing','generated','failed')"),
        Index("ix_report_exports_scope_time", "organization_id", "created_at"),
    )

    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(20))
    format: Mapped[str] = mapped_column(String(4))
    status: Mapped[str] = mapped_column(String(10))
    filters: Mapped[dict[str, object]] = mapped_column(JSONB)


class LedgerImport(Owned, Base):
    __tablename__ = "ledger_imports"
    __table_args__ = (
        UniqueConstraint("organization_id", "fingerprint"),
        CheckConstraint("row_count BETWEEN 1 AND 500"),
    )

    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    row_count: Mapped[int]
