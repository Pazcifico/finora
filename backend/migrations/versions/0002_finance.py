"""Create the organization-scoped financial ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0002_finance"
down_revision = "0001_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "financial_accounts",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("opening_balance", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("currency IN ('USD','BRL','EUR')"),
        sa.CheckConstraint("kind IN ('checking','savings','cash','wallet','other')"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "id"),
        sa.UniqueConstraint("organization_id", "id", "currency"),
    )
    op.create_index(
        op.f("ix_financial_accounts_organization_id"),
        "financial_accounts",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "financial_audit_events",
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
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
        op.f("ix_financial_audit_events_organization_id"),
        "financial_audit_events",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "financial_idempotency",
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "actor_id", "key"),
    )
    op.create_index(
        op.f("ix_financial_idempotency_organization_id"),
        "financial_idempotency",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "transaction_categories",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("direction", sa.String(length=7), nullable=False),
        sa.Column("icon", sa.String(length=20), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("direction IN ('income','expense')"),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "direction", "name"),
        sa.UniqueConstraint("organization_id", "id", "direction"),
    )
    op.create_index(
        op.f("ix_transaction_categories_organization_id"),
        "transaction_categories",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "financial_transfers",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("destination_id", sa.Uuid(), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.String(length=100), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0 AND source_id <> destination_id"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "destination_id", "currency"],
            [
                "financial_accounts.organization_id",
                "financial_accounts.id",
                "financial_accounts.currency",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "source_id", "currency"],
            [
                "financial_accounts.organization_id",
                "financial_accounts.id",
                "financial_accounts.currency",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_financial_transfer_period",
        "financial_transfers",
        ["organization_id", "currency", "date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_financial_transfers_organization_id"),
        "financial_transfers",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "recurring_transaction_rules",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(length=7), nullable=False),
        sa.Column("frequency", sa.String(length=8), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("next_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("description", sa.String(length=100), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("frequency IN ('weekly','monthly','annual')"),
        sa.CheckConstraint("amount > 0"),
        sa.CheckConstraint(
            "next_date >= start_date AND (end_date IS NULL OR end_date >= start_date)"
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "account_id", "currency"],
            [
                "financial_accounts.organization_id",
                "financial_accounts.id",
                "financial_accounts.currency",
            ],
        ),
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
        sa.UniqueConstraint("organization_id", "id"),
    )
    op.create_index(
        "ix_recurring_due",
        "recurring_transaction_rules",
        ["organization_id", "active", "next_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_recurring_transaction_rules_organization_id"),
        "recurring_transaction_rules",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "financial_transactions",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("direction", sa.String(length=7), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=False),
        sa.Column("rule_id", sa.Uuid(), nullable=True),
        sa.Column("occurrence_date", sa.Date(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("description", sa.String(length=100), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("(rule_id IS NULL) = (occurrence_date IS NULL)"),
        sa.CheckConstraint("amount > 0"),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "account_id", "currency"],
            [
                "financial_accounts.organization_id",
                "financial_accounts.id",
                "financial_accounts.currency",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "category_id", "direction"],
            [
                "transaction_categories.organization_id",
                "transaction_categories.id",
                "transaction_categories.direction",
            ],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "rule_id"],
            ["recurring_transaction_rules.organization_id", "recurring_transaction_rules.id"],
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("rule_id", "occurrence_date"),
    )
    op.create_index(
        "ix_financial_transaction_period",
        "financial_transactions",
        ["organization_id", "currency", "date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_financial_transactions_organization_id"),
        "financial_transactions",
        ["organization_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_financial_transactions_organization_id"), table_name="financial_transactions"
    )
    op.drop_index("ix_financial_transaction_period", table_name="financial_transactions")
    op.drop_table("financial_transactions")
    op.drop_index(
        op.f("ix_recurring_transaction_rules_organization_id"),
        table_name="recurring_transaction_rules",
    )
    op.drop_index("ix_recurring_due", table_name="recurring_transaction_rules")
    op.drop_table("recurring_transaction_rules")
    op.drop_index(op.f("ix_financial_transfers_organization_id"), table_name="financial_transfers")
    op.drop_index("ix_financial_transfer_period", table_name="financial_transfers")
    op.drop_table("financial_transfers")
    op.drop_index(
        op.f("ix_transaction_categories_organization_id"), table_name="transaction_categories"
    )
    op.drop_table("transaction_categories")
    op.drop_index(
        op.f("ix_financial_idempotency_organization_id"), table_name="financial_idempotency"
    )
    op.drop_table("financial_idempotency")
    op.drop_index(
        op.f("ix_financial_audit_events_organization_id"), table_name="financial_audit_events"
    )
    op.drop_table("financial_audit_events")
    op.drop_index(op.f("ix_financial_accounts_organization_id"), table_name="financial_accounts")
    op.drop_table("financial_accounts")
