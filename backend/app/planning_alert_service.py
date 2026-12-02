from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.finance_service import audit_event
from app.identity_models import utcnow
from app.planning_models import Alert, AlertRule, Budget, Goal
from app.planning_service import ZERO, budget_totals, cash_balance

DEFAULT_THRESHOLDS = {
    "budget_near": Decimal(80),
    "budget_reached": Decimal(100),
    "budget_over": Decimal(100),
    "goal_due": Decimal(14),
    "goal_complete": ZERO,
}


def evaluate_alerts(db: Session, org: UUID, actor: UUID, currency: str) -> int:
    current = utcnow().date()
    configured = {
        rule.kind: rule
        for rule in db.scalars(
            select(AlertRule).where(
                AlertRule.organization_id == org,
                AlertRule.currency == currency,
            )
        )
    }

    def threshold(kind: str) -> Decimal | None:
        rule = configured.get(kind)
        return (rule.threshold if rule.active else None) if rule else DEFAULT_THRESHOLDS.get(kind)

    events: list[dict[str, object]] = []

    def emit(kind: str, subject: UUID | None, instance: str, label: str) -> None:
        events.append(
            {
                "organization_id": org,
                "kind": kind,
                "currency": currency,
                "subject_id": subject,
                "label": label,
                "dedup_key": f"{kind}:{currency}:{instance}",
            }
        )

    budgets = list(
        db.scalars(
            select(Budget).where(
                Budget.organization_id == org,
                Budget.currency == currency,
                Budget.archived.is_(False),
                Budget.start_date <= current,
                Budget.end_date >= current,
            )
        )
    )
    spending = budget_totals(db, org, [row.id for row in budgets])
    warning = threshold("budget_near")
    for budget in budgets:
        spent = spending.get(budget.id, ZERO)
        kind = (
            "budget_over"
            if spent > budget.amount
            else "budget_reached"
            if spent == budget.amount
            else (
                "budget_near"
                if warning is not None and spent * 100 >= budget.amount * warning
                else None
            )
        )
        if kind and threshold(kind) is not None:
            emit(kind, budget.id, f"{budget.id}:{budget.start_date}:{budget.end_date}", budget.name)
    notice_window = threshold("goal_due")
    for goal in db.scalars(
        select(Goal).where(
            Goal.organization_id == org,
            Goal.currency == currency,
            Goal.archived.is_(False),
        )
    ):
        if goal.status == "completed" and threshold("goal_complete") is not None:
            emit("goal_complete", goal.id, str(goal.id), goal.name)
        if (
            goal.status == "active"
            and notice_window is not None
            and ZERO <= (goal.due_date - current).days <= notice_window
        ):
            emit("goal_due", goal.id, f"{goal.id}:{goal.due_date}", goal.name)
    rule = configured.get("low_balance")
    if rule and rule.active:
        below = cash_balance(db, org, currency, current) < rule.threshold
        if below and not rule.breached:
            rule.episode += 1
            emit("low_balance", rule.id, f"{rule.id}:{rule.episode}", currency)
        rule.breached = below
    created = 0
    if events:
        statement = (
            insert(Alert)
            .values(events)
            .on_conflict_do_nothing(
                index_elements=[Alert.organization_id, Alert.dedup_key],
            )
            .returning(Alert.id)
        )
        for item in db.scalars(statement):
            audit_event(db, org, actor, "financial_alert_generated", item)
            created += 1
    return created
