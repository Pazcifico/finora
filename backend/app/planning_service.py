from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.finance_models import Account, Category, Entry, Rule
from app.finance_service import balances, next_occurrence
from app.identity_security import rejected
from app.planning_models import Adjustment, Budget, Contribution, Goal, PlannedMovement, Scenario

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def period_bounds(start: date, end: date | None, period: str) -> tuple[date, date]:
    if not 1900 <= start.year <= 8999:
        raise rejected(422, "invalid_planning_period")
    if period == "custom":
        if end is None or not start <= end <= start + timedelta(days=3659):
            raise rejected(422, "invalid_planning_period")
        return start, end
    months = {"monthly": 1, "quarterly": 3, "annual": 12}[period]
    if start.day != 1 or (start.month - 1) % months:
        raise rejected(422, "invalid_planning_period")
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    completion = date(year, month + 1, 1) - timedelta(days=1)
    if end is not None and end != completion:
        raise rejected(422, "invalid_planning_period")
    return start, completion


def budget_totals(db: Session, org: UUID, ids: list[UUID]) -> dict[UUID, Decimal]:
    return dict(
        db.execute(
            select(Budget.id, func.coalesce(func.sum(Entry.amount), ZERO))
            .outerjoin(
                Entry,
                and_(
                    Entry.organization_id == Budget.organization_id,
                    Entry.category_id == Budget.category_id,
                    Entry.currency == Budget.currency,
                    Entry.direction == "expense",
                    Entry.cancelled_at.is_(None),
                    Entry.date.between(Budget.start_date, Budget.end_date),
                ),
            )
            .where(Budget.organization_id == org, Budget.id.in_(ids))
            .group_by(Budget.id)
        )
        .tuples()
        .all()
    )


def goal_totals(db: Session, org: UUID, ids: list[UUID]) -> dict[UUID, Decimal]:
    return dict(
        db.execute(
            select(Contribution.goal_id, func.sum(Contribution.amount))
            .where(
                Contribution.organization_id == org,
                Contribution.goal_id.in_(ids),
            )
            .group_by(Contribution.goal_id)
        )
        .tuples()
        .all()
    )


def usage(spent: Decimal, limit: Decimal) -> str:
    if spent > limit:
        return "over"
    if spent == limit:
        return "reached"
    return "near" if spent * 5 >= limit * 4 else "within"


def budget_view(row: Budget, spent: Decimal) -> dict[str, object]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "currency": row.currency,
        "amount": str(row.amount),
        "category_id": row.category_id,
        "period": row.period,
        "start_date": row.start_date,
        "end_date": row.end_date,
        "archived": row.archived,
        "spent": str(spent),
        "remaining": str(max(row.amount - spent, ZERO)),
        "excess": str(max(spent - row.amount, ZERO)),
        "state": usage(spent, row.amount),
        "utilization": str((spent * 100 / row.amount).quantize(CENT, rounding=ROUND_HALF_EVEN)),
    }


def goal_view(row: Goal, saved: Decimal) -> dict[str, object]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "currency": row.currency,
        "amount": str(row.amount),
        "saved": str(saved),
        "due_date": row.due_date,
        "priority": row.priority,
        "status": "archived" if row.archived else row.status,
    }


def cash_balance(db: Session, org: UUID, currency: str, today: date) -> Decimal:
    return sum((Decimal(str(row["balance"])) for row in balances(db, org, today, currency)), ZERO)


def occurrences(rule: Rule, start: date, end: date) -> list[date]:
    current = rule.next_date
    if current < start:
        if rule.frequency == "weekly":
            current += timedelta(days=((start - current).days // 7) * 7)
        else:
            step = 12 if rule.frequency == "annual" else 1
            months = (start.year - current.year) * 12 + start.month - current.month
            year, month = divmod(
                current.year * 12 + current.month - 1 + (months // step) * step, 12
            )
            current = date(
                year, month + 1, min(rule.start_date.day, monthrange(year, month + 1)[1])
            )
        if current < start:
            current = next_occurrence(current, rule.start_date, rule.frequency)
    result = []
    while current <= end and (rule.end_date is None or current <= rule.end_date):
        result.append(current)
        current = next_occurrence(current, rule.start_date, rule.frequency)
    return result


def future_events(
    db: Session,
    org: UUID,
    currency: str,
    start: date,
    end: date,
    *,
    include_planned: bool = True,
) -> list[tuple[date, str, str, Decimal, str]]:
    existing = set(
        db.execute(
            select(Entry.rule_id, Entry.occurrence_date).where(
                Entry.organization_id == org,
                Entry.currency == currency,
                Entry.occurrence_date.between(start, end),
            )
        )
        .tuples()
        .all()
    )
    future = (
        []
        if not include_planned
        else [
            (row.event_date, row.name, row.direction, row.amount, "planned")
            for row in db.scalars(
                select(PlannedMovement).where(
                    PlannedMovement.organization_id == org,
                    PlannedMovement.currency == currency,
                    PlannedMovement.archived.is_(False),
                    PlannedMovement.event_date.between(start, end),
                )
            )
        ]
    )
    for rule in db.scalars(
        select(Rule)
        .join(Account, Account.id == Rule.account_id)
        .join(
            Category,
            Category.id == Rule.category_id,
        )
        .where(
            Rule.organization_id == org,
            Rule.currency == currency,
            Rule.active.is_(True),
            Rule.next_date <= end,
            Account.archived.is_(False),
            Category.archived.is_(False),
        )
    ):
        future.extend(
            (day, rule.description, rule.direction, rule.amount, "recurring")
            for day in occurrences(rule, start, end)
            if (rule.id, day) not in existing
        )
    return future


def projection(
    db: Session,
    org: UUID,
    currency: str,
    today: date,
    days: int,
    scenario: Scenario | None,
) -> dict[str, object]:
    start = today + timedelta(days=1)
    end = today + timedelta(days=days)
    history = dict(
        db.execute(
            select(Entry.direction, func.sum(Entry.amount))
            .where(
                Entry.organization_id == org,
                Entry.currency == currency,
                Entry.cancelled_at.is_(None),
                Entry.date.between(today - timedelta(days=29), today),
                Entry.rule_id.is_(None),
            )
            .group_by(Entry.direction)
        )
        .tuples()
        .all()
    )
    daily_known: defaultdict[date, Decimal] = defaultdict(lambda: ZERO)
    for day, _label, direction, amount, _source in future_events(
        db,
        org,
        currency,
        start,
        end,
        include_planned=False,
    ):
        daily_known[day] += amount if direction == "income" else -amount
    for day, direction, amount in db.execute(
        select(
            PlannedMovement.event_date, PlannedMovement.direction, func.sum(PlannedMovement.amount)
        )
        .where(
            PlannedMovement.organization_id == org,
            PlannedMovement.currency == currency,
            PlannedMovement.archived.is_(False),
            PlannedMovement.event_date.between(start, end),
        )
        .group_by(PlannedMovement.event_date, PlannedMovement.direction)
    ):
        daily_known[day] += amount if direction == "income" else -amount
    for day, direction, amount in db.execute(
        select(
            Entry.date,
            Entry.direction,
            func.sum(
                Entry.amount,
            ),
        )
        .where(
            Entry.organization_id == org,
            Entry.currency == currency,
            Entry.cancelled_at.is_(None),
            Entry.date.between(start, end),
        )
        .group_by(Entry.date, Entry.direction)
    ):
        daily_known[day] += amount if direction == "income" else -amount
    adjustments: defaultdict[date, Decimal] = defaultdict(lambda: ZERO)
    if scenario:
        for row in db.scalars(
            select(Adjustment).where(
                Adjustment.organization_id == org,
                Adjustment.scenario_id == scenario.id,
                Adjustment.event_date.between(start, end),
            )
        ):
            adjustments[row.event_date] += row.amount if row.kind == "income" else -row.amount
    balance = cash_balance(db, org, currency, today)
    known = ZERO
    hypothetical = ZERO
    points = []
    for index in range(1, days + 1):
        day = today + timedelta(days=index)
        known += daily_known[day]
        hypothetical += adjustments[day]
        income = history.get("income", ZERO)
        expense = history.get("expense", ZERO)
        baseline = ((income - expense) * index / 30).quantize(CENT, rounding=ROUND_HALF_EVEN)
        alternate = baseline
        if scenario:
            delta = income * scenario.income_bps - expense * scenario.expense_bps
            alternate = ((income - expense + delta / 10000) * index / 30).quantize(
                CENT,
                rounding=ROUND_HALF_EVEN,
            )
        points.append(
            {
                "date": day,
                "known": str(known),
                "estimate": str(baseline),
                "base": str(balance + known + baseline),
                "scenario": str(balance + known + alternate + hypothetical) if scenario else None,
            }
        )
    return {
        "currency": currency,
        "opening": str(balance),
        "history_income": str(history.get("income", ZERO)),
        "history_expense": str(history.get("expense", ZERO)),
        "points": points,
    }
