"""Add organization budgets, goals, alerts and planning."""

import sqlalchemy as sa
from alembic import op

revision = "0003_planning"
down_revision = "0002_finance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "financial_alert_rules",
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("threshold", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("breached", sa.Boolean(), nullable=False),
        sa.Column("episode", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("currency IN ('USD','BRL','EUR')"),
        sa.CheckConstraint(
            "kind IN ('budget_near','budget_reached','budget_over',"
            "'goal_due','goal_complete','low_balance')"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "kind", "currency"),
    )
    op.create_index(
        op.f("ix_financial_alert_rules_organization_id"),
        "financial_alert_rules",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "financial_alerts",
        sa.Column("dedup_key", sa.String(length=120), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "dedup_key"),
    )
    op.create_index(
        "ix_financial_alert_history",
        "financial_alerts",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_financial_alerts_organization_id"),
        "financial_alerts",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "financial_goals",
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("priority", sa.String(length=6), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("currency IN ('USD','BRL','EUR') AND amount > 0"),
        sa.CheckConstraint(
            "priority IN ('low','medium','high') AND status IN ('active','paused','completed')"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_index(
        op.f("ix_financial_goals_organization_id"),
        "financial_goals",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "planning_movements",
        sa.Column("direction", sa.String(length=7), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "currency IN ('USD','BRL','EUR') AND direction IN ('income','expense') AND amount > 0"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_planning_movements_organization_id"),
        "planning_movements",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        "ix_planning_movements_period",
        "planning_movements",
        ["organization_id", "currency", "event_date"],
        unique=False,
    )
    op.create_table(
        "planning_scenarios",
        sa.Column("income_bps", sa.Integer(), nullable=False),
        sa.Column("expense_bps", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("currency IN ('USD','BRL','EUR')"),
        sa.CheckConstraint(
            "income_bps BETWEEN -10000 AND 100000 AND expense_bps BETWEEN -10000 AND 100000"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_index(
        op.f("ix_planning_scenarios_organization_id"),
        "planning_scenarios",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "budgets",
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(length=7), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("period", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("currency IN ('USD','BRL','EUR')"),
        sa.CheckConstraint("direction = 'expense' AND amount > 0 AND end_date >= start_date"),
        sa.CheckConstraint("period IN ('monthly','quarterly','annual','custom')"),
        sa.ForeignKeyConstraint(
            ["organization_id", "category_id", "direction"],
            [
                "transaction_categories.organization_id",
                "transaction_categories.id",
                "transaction_categories.direction",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_budgets_organization_id"), "budgets", ["organization_id"], unique=False
    )
    op.create_index(
        "ix_budgets_scope_period",
        "budgets",
        ["organization_id", "category_id", "currency", "start_date"],
        unique=False,
    )
    op.create_table(
        "goal_contributions",
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("contribution_date", sa.Date(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "goal_id"],
            ["financial_goals.organization_id", "financial_goals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_goal_contributions_goal",
        "goal_contributions",
        ["organization_id", "goal_id", "contribution_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_goal_contributions_organization_id"),
        "goal_contributions",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "scenario_adjustments",
        sa.Column("scenario_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('income','expense','investment') AND amount > 0"),
        sa.ForeignKeyConstraint(
            ["organization_id", "scenario_id"],
            ["planning_scenarios.organization_id", "planning_scenarios.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_scenario_adjustments_organization_id"),
        "scenario_adjustments",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        "ix_scenario_adjustments_scope",
        "scenario_adjustments",
        ["organization_id", "scenario_id", "event_date"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_scenario_adjustments_scope", table_name="scenario_adjustments")
    op.drop_index(
        op.f("ix_scenario_adjustments_organization_id"), table_name="scenario_adjustments"
    )
    op.drop_table("scenario_adjustments")
    op.drop_index(op.f("ix_goal_contributions_organization_id"), table_name="goal_contributions")
    op.drop_index("ix_goal_contributions_goal", table_name="goal_contributions")
    op.drop_table("goal_contributions")
    op.drop_index("ix_budgets_scope_period", table_name="budgets")
    op.drop_index(op.f("ix_budgets_organization_id"), table_name="budgets")
    op.drop_table("budgets")
    op.drop_index(op.f("ix_planning_scenarios_organization_id"), table_name="planning_scenarios")
    op.drop_table("planning_scenarios")
    op.drop_index("ix_planning_movements_period", table_name="planning_movements")
    op.drop_index(op.f("ix_planning_movements_organization_id"), table_name="planning_movements")
    op.drop_table("planning_movements")
    op.drop_index(op.f("ix_financial_goals_organization_id"), table_name="financial_goals")
    op.drop_table("financial_goals")
    op.drop_index(op.f("ix_financial_alerts_organization_id"), table_name="financial_alerts")
    op.drop_index("ix_financial_alert_history", table_name="financial_alerts")
    op.drop_table("financial_alerts")
    op.drop_index(
        op.f("ix_financial_alert_rules_organization_id"), table_name="financial_alert_rules"
    )
    op.drop_table("financial_alert_rules")
