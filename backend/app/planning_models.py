from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.finance_models import MONEY, Owned


class Plan(Owned):
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), default="")
    currency: Mapped[str] = mapped_column(String(3))
    archived: Mapped[bool] = mapped_column(default=False)


class Budget(Plan, Base):
    __tablename__ = "budgets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "category_id", "direction"],
            [
                "transaction_categories.organization_id",
                "transaction_categories.id",
                "transaction_categories.direction",
            ],
        ),
        CheckConstraint("direction = 'expense' AND amount > 0 AND end_date >= start_date"),
        CheckConstraint("currency IN ('USD','BRL','EUR')"),
        CheckConstraint("period IN ('monthly','quarterly','annual','custom')"),
        Index(
            "ix_budgets_scope_period", "organization_id", "category_id", "currency", "start_date"
        ),
    )
    category_id: Mapped[UUID]
    direction: Mapped[str] = mapped_column(String(7), default="expense")
    amount: Mapped[Decimal] = mapped_column(MONEY)
    start_date: Mapped[date]
    end_date: Mapped[date]
    period: Mapped[str] = mapped_column(String(10))


class Goal(Plan, Base):
    __tablename__ = "financial_goals"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        CheckConstraint("currency IN ('USD','BRL','EUR') AND amount > 0"),
        CheckConstraint(
            "priority IN ('low','medium','high') AND status IN ('active','paused','completed')"
        ),
    )
    amount: Mapped[Decimal] = mapped_column(MONEY)
    due_date: Mapped[date]
    priority: Mapped[str] = mapped_column(String(6))
    status: Mapped[str] = mapped_column(String(10), default="active")


class Contribution(Owned, Base):
    __tablename__ = "goal_contributions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "goal_id"],
            ["financial_goals.organization_id", "financial_goals.id"],
        ),
        CheckConstraint("amount > 0"),
        Index("ix_goal_contributions_goal", "organization_id", "goal_id", "contribution_date"),
    )
    goal_id: Mapped[UUID]
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    contribution_date: Mapped[date]
    note: Mapped[str] = mapped_column(String(500), default="")


class AlertRule(Owned, Base):
    __tablename__ = "financial_alert_rules"
    __table_args__ = (
        UniqueConstraint("organization_id", "kind", "currency"),
        UniqueConstraint("organization_id", "id"),
        CheckConstraint(
            "kind IN ('budget_near','budget_reached','budget_over',"
            "'goal_due','goal_complete','low_balance')"
        ),
        CheckConstraint("currency IN ('USD','BRL','EUR')"),
    )
    kind: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3))
    threshold: Mapped[Decimal] = mapped_column(MONEY)
    active: Mapped[bool] = mapped_column(default=True)
    breached: Mapped[bool] = mapped_column(default=False)
    episode: Mapped[int] = mapped_column(default=0)


class Alert(Owned, Base):
    __tablename__ = "financial_alerts"
    __table_args__ = (
        UniqueConstraint("organization_id", "dedup_key"),
        Index("ix_financial_alert_history", "organization_id", "created_at"),
    )
    dedup_key: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3))
    subject_id: Mapped[UUID | None]
    label: Mapped[str] = mapped_column(String(100))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Scenario(Plan, Base):
    __tablename__ = "planning_scenarios"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        CheckConstraint("currency IN ('USD','BRL','EUR')"),
        CheckConstraint(
            "income_bps BETWEEN -10000 AND 100000 AND expense_bps BETWEEN -10000 AND 100000"
        ),
    )
    income_bps: Mapped[int]
    expense_bps: Mapped[int]


class Adjustment(Owned, Base):
    __tablename__ = "scenario_adjustments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "scenario_id"],
            ["planning_scenarios.organization_id", "planning_scenarios.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("kind IN ('income','expense','investment') AND amount > 0"),
        Index("ix_scenario_adjustments_scope", "organization_id", "scenario_id", "event_date"),
    )
    scenario_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(100))
    event_date: Mapped[date]
    amount: Mapped[Decimal] = mapped_column(MONEY)


class PlannedMovement(Plan, Base):
    __tablename__ = "planning_movements"
    __table_args__ = (
        CheckConstraint(
            "currency IN ('USD','BRL','EUR') AND direction IN ('income','expense') AND amount > 0"
        ),
        Index("ix_planning_movements_period", "organization_id", "currency", "event_date"),
    )
    direction: Mapped[str] = mapped_column(String(7))
    amount: Mapped[Decimal] = mapped_column(MONEY)
    event_date: Mapped[date]
