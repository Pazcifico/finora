from datetime import date as FinancialDate
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.identity_models import utcnow

MONEY = Numeric(18, 2)


class Owned:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Account(Owned, Base):
    __tablename__ = "financial_accounts"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "id", "currency"),
        CheckConstraint("currency IN ('USD','BRL','EUR')"),
        CheckConstraint("kind IN ('checking','savings','cash','wallet','other')"),
    )
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), default="")
    currency: Mapped[str] = mapped_column(String(3))
    kind: Mapped[str] = mapped_column(String(12))
    opening_balance: Mapped[Decimal] = mapped_column(MONEY)
    archived: Mapped[bool] = mapped_column(default=False)


class Category(Owned, Base):
    __tablename__ = "transaction_categories"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", "direction"),
        UniqueConstraint("organization_id", "direction", "name"),
        CheckConstraint("direction IN ('income','expense')"),
    )
    name: Mapped[str] = mapped_column(String(100))
    direction: Mapped[str] = mapped_column(String(7))
    icon: Mapped[str] = mapped_column(String(20))
    color: Mapped[str] = mapped_column(String(7))
    archived: Mapped[bool] = mapped_column(default=False)


def account_fk(field: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["organization_id", field, "currency"],
        [
            "financial_accounts.organization_id",
            "financial_accounts.id",
            "financial_accounts.currency",
        ],
    )


def category_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["organization_id", "category_id", "direction"],
        [
            "transaction_categories.organization_id",
            "transaction_categories.id",
            "transaction_categories.direction",
        ],
    )


class Movement(Owned):
    description: Mapped[str] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str] = mapped_column(String(3))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class Entry(Movement, Base):
    __tablename__ = "financial_transactions"
    __table_args__ = (
        account_fk("account_id"),
        category_fk(),
        CheckConstraint("amount > 0"),
        ForeignKeyConstraint(
            ["organization_id", "rule_id"],
            ["recurring_transaction_rules.organization_id", "recurring_transaction_rules.id"],
        ),
        UniqueConstraint("rule_id", "occurrence_date"),
        CheckConstraint("(rule_id IS NULL) = (occurrence_date IS NULL)"),
        Index("ix_financial_transaction_period", "organization_id", "currency", "date"),
    )
    date: Mapped[FinancialDate]
    account_id: Mapped[UUID]
    category_id: Mapped[UUID]
    direction: Mapped[str] = mapped_column(String(7))
    notes: Mapped[str] = mapped_column(String(500), default="")
    rule_id: Mapped[UUID | None]
    occurrence_date: Mapped[FinancialDate | None]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Transfer(Movement, Base):
    __tablename__ = "financial_transfers"
    __table_args__ = (
        account_fk("source_id"),
        account_fk("destination_id"),
        CheckConstraint("amount > 0 AND source_id <> destination_id"),
        Index("ix_financial_transfer_period", "organization_id", "currency", "date"),
    )
    date: Mapped[FinancialDate]
    source_id: Mapped[UUID]
    destination_id: Mapped[UUID]
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Rule(Movement, Base):
    __tablename__ = "recurring_transaction_rules"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        account_fk("account_id"),
        category_fk(),
        CheckConstraint("amount > 0"),
        CheckConstraint("frequency IN ('weekly','monthly','annual')"),
        CheckConstraint("next_date >= start_date AND (end_date IS NULL OR end_date >= start_date)"),
        Index("ix_recurring_due", "organization_id", "active", "next_date"),
    )
    account_id: Mapped[UUID]
    category_id: Mapped[UUID]
    direction: Mapped[str] = mapped_column(String(7))
    frequency: Mapped[str] = mapped_column(String(8))
    start_date: Mapped[FinancialDate]
    next_date: Mapped[FinancialDate]
    end_date: Mapped[FinancialDate | None]
    active: Mapped[bool] = mapped_column(default=True)


class FinanceAudit(Owned, Base):
    __tablename__ = "financial_audit_events"
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[UUID]


class FinanceRequest(Owned, Base):
    __tablename__ = "financial_idempotency"
    __table_args__ = (UniqueConstraint("organization_id", "actor_id", "key"),)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    key: Mapped[UUID]
    fingerprint: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[UUID]
