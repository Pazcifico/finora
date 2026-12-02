from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select

from app.finance_api import Key, Limit, Offset, Read, Write, category, today
from app.finance_models import Entry, Owned
from app.finance_schemas import Currency
from app.finance_service import audit_event, create_record, lock_organization, operation_key, owned
from app.identity_security import DB, protect_write, rejected
from app.planning_alert_service import evaluate_alerts
from app.planning_models import (
    Adjustment,
    Budget,
    Contribution,
    Goal,
    PlannedMovement,
    Scenario,
)
from app.planning_schemas import (
    BudgetInput,
    ContributionInput,
    GoalInput,
    GoalStatus,
    MovementInput,
    ScenarioInput,
)
from app.planning_service import (
    ZERO,
    budget_totals,
    budget_view,
    future_events,
    goal_totals,
    goal_view,
    period_bounds,
    projection,
)

router = APIRouter(prefix="/api/v1/organizations/{org}/finance", tags=["planning"])
writes = [Depends(protect_write)]


def audit_commit(db: DB, org: UUID, actor: UUID, action: str, row: Owned) -> None:
    audit_event(db, org, actor, action, row.id)
    db.commit()


def validate_budget(
    db: DB, org: UUID, data: BudgetInput, record: UUID | None = None
) -> tuple[date, date]:
    category(db, org, data.category_id, "expense")
    start, end = period_bounds(data.start_date, data.end_date, data.period)
    overlap = select(Budget.id).where(
        Budget.organization_id == org,
        Budget.category_id == data.category_id,
        Budget.currency == data.currency,
        Budget.archived.is_(False),
        Budget.start_date <= end,
        Budget.end_date >= start,
    )
    if record:
        overlap = overlap.where(Budget.id != record)
    if db.scalar(overlap.limit(1)):
        raise rejected(409, "budget_period_overlap")
    return start, end


@router.get("/budgets")
def budgets(
    org: UUID,
    db: DB,
    _access: Read,
    limit: Limit = 20,
    offset: Offset = 0,
    currency: Currency | None = None,
    include_archived: bool = False,
) -> list[dict[str, object]]:
    lock_organization(db, org, read=True)
    query = select(Budget).where(Budget.organization_id == org)
    if currency:
        query = query.where(Budget.currency == currency)
    if not include_archived:
        query = query.where(Budget.archived.is_(False))
    rows = list(
        db.scalars(query.order_by(Budget.start_date.desc(), Budget.id).limit(limit).offset(offset))
    )
    totals = budget_totals(db, org, [row.id for row in rows])
    return [budget_view(row, totals.get(row.id, ZERO)) for row in rows]


@router.get("/budgets/summary")
def budget_summary(
    org: UUID,
    db: DB,
    _access: Read,
    currency: Currency = "USD",
    on: date | None = None,
) -> dict[str, object]:
    lock_organization(db, org, read=True)
    day = on or today()
    rows = list(
        db.scalars(
            select(Budget)
            .where(
                Budget.organization_id == org,
                Budget.currency == currency,
                Budget.archived.is_(False),
                Budget.start_date <= day,
                Budget.end_date >= day,
            )
            .order_by(Budget.name, Budget.id)
        )
    )
    totals = budget_totals(db, org, [row.id for row in rows])
    amount = sum((row.amount for row in rows), ZERO)
    spent = sum(totals.values(), ZERO)
    return {
        "currency": currency,
        "planned": str(amount),
        "spent": str(spent),
        "remaining": str(
            sum((max(row.amount - totals.get(row.id, ZERO), ZERO) for row in rows), ZERO)
        ),
        "excess": str(
            sum((max(totals.get(row.id, ZERO) - row.amount, ZERO) for row in rows), ZERO)
        ),
        "budgets": [budget_view(row, totals.get(row.id, ZERO)) for row in rows],
    }


@router.get("/budgets/{record}")
def get_budget(org: UUID, record: UUID, db: DB, _access: Read) -> dict[str, object]:
    lock_organization(db, org, read=True)
    row = owned(db, Budget, org, record)
    month = func.date_trunc("month", Entry.date)
    monthly = db.execute(
        select(month, func.sum(Entry.amount))
        .where(
            Entry.organization_id == org,
            Entry.category_id == row.category_id,
            Entry.currency == row.currency,
            Entry.direction == "expense",
            Entry.cancelled_at.is_(None),
            Entry.date.between(row.start_date, row.end_date),
        )
        .group_by(month)
        .order_by(month)
    ).all()
    return {
        **budget_view(row, sum((amount for _month, amount in monthly), ZERO)),
        "evolution": [
            {"month": value.date().isoformat(), "spent": str(amount)} for value, amount in monthly
        ],
    }


@router.post("/budgets", dependencies=writes, status_code=201)
def create_budget(
    org: UUID, data: BudgetInput, key: Key, db: DB, access: Write
) -> dict[str, object]:
    previous, signature = operation_key(db, org, access.user_id, key, "budget_created", data)
    if previous:
        return get_budget(org, previous, db, access)
    start, end = validate_budget(db, org, data)
    row = Budget(
        organization_id=org,
        **data.model_dump(exclude={"start_date", "end_date"}),
        start_date=start,
        end_date=end,
    )
    create_record(
        db,
        row,
        access.user_id,
        key,
        signature,
        "budget_created",
        lambda: evaluate_alerts(db, org, access.user_id, row.currency),
    )
    return get_budget(org, row.id, db, access)


@router.put("/budgets/{record}", dependencies=writes)
def edit_budget(
    org: UUID, record: UUID, data: BudgetInput, db: DB, access: Write
) -> dict[str, object]:
    row = owned(db, Budget, org, record)
    if row.archived:
        raise rejected(409, "planning_record_archived")
    row.start_date, row.end_date = validate_budget(db, org, data, record)
    for field, value in data.model_dump(exclude={"start_date", "end_date"}).items():
        setattr(row, field, value)
    db.flush()
    evaluate_alerts(db, org, access.user_id, row.currency)
    audit_commit(db, org, access.user_id, "budget_updated", row)
    return get_budget(org, row.id, db, access)


@router.delete("/budgets/{record}", dependencies=writes, status_code=204)
def archive_budget(org: UUID, record: UUID, db: DB, access: Write) -> None:
    row = owned(db, Budget, org, record)
    if not row.archived:
        row.archived = True
        audit_commit(db, org, access.user_id, "budget_archived", row)


@router.get("/goals")
def goals(
    org: UUID,
    db: DB,
    _access: Read,
    limit: Limit = 20,
    offset: Offset = 0,
    currency: Currency | None = None,
    include_archived: bool = False,
) -> list[dict[str, object]]:
    lock_organization(db, org, read=True)
    query = select(Goal).where(Goal.organization_id == org)
    if currency:
        query = query.where(Goal.currency == currency)
    if not include_archived:
        query = query.where(Goal.archived.is_(False))
    rows = list(db.scalars(query.order_by(Goal.due_date, Goal.id).limit(limit).offset(offset)))
    totals = goal_totals(db, org, [row.id for row in rows])
    return [goal_view(row, totals.get(row.id, ZERO)) for row in rows]


@router.get("/goals/{record}")
def get_goal(org: UUID, record: UUID, db: DB, _access: Read) -> dict[str, object]:
    lock_organization(db, org, read=True)
    row = owned(db, Goal, org, record)
    return goal_view(row, goal_totals(db, org, [row.id]).get(row.id, ZERO))


@router.post("/goals", dependencies=writes, status_code=201)
def create_goal(org: UUID, data: GoalInput, key: Key, db: DB, access: Write) -> dict[str, object]:
    previous, signature = operation_key(db, org, access.user_id, key, "goal_created", data)
    if previous:
        return get_goal(org, previous, db, access)
    row = Goal(organization_id=org, **data.model_dump())
    create_record(
        db,
        row,
        access.user_id,
        key,
        signature,
        "goal_created",
        lambda: evaluate_alerts(db, org, access.user_id, row.currency),
    )
    return goal_view(row, ZERO)


@router.put("/goals/{record}", dependencies=writes)
def edit_goal(org: UUID, record: UUID, data: GoalInput, db: DB, access: Write) -> dict[str, object]:
    row = owned(db, Goal, org, record)
    if row.archived or data.currency != row.currency:
        raise rejected(409, "goal_locked")
    saved = goal_totals(db, org, [record]).get(record, ZERO)
    for field, value in data.model_dump(exclude={"currency"}).items():
        setattr(row, field, value)
    if saved >= row.amount:
        row.status = "completed"
    elif row.status == "completed":
        row.status = "active"
    db.flush()
    evaluate_alerts(db, org, access.user_id, row.currency)
    audit_commit(db, org, access.user_id, "goal_updated", row)
    return goal_view(row, saved)


@router.patch("/goals/{record}", dependencies=writes)
def update_goal(
    org: UUID, record: UUID, data: GoalStatus, db: DB, access: Write
) -> dict[str, object]:
    row = owned(db, Goal, org, record)
    saved = goal_totals(db, org, [record]).get(record, ZERO)
    if row.archived or ((data.status == "completed") != (saved >= row.amount)):
        raise rejected(409, "invalid_goal_state")
    if row.status != data.status:
        row.status = data.status
        db.flush()
        evaluate_alerts(db, org, access.user_id, row.currency)
        audit_commit(db, org, access.user_id, "goal_status_changed", row)
    return goal_view(row, saved)


@router.delete("/goals/{record}", dependencies=writes, status_code=204)
def archive_goal(org: UUID, record: UUID, db: DB, access: Write) -> None:
    row = owned(db, Goal, org, record)
    if not row.archived:
        row.archived = True
        audit_commit(db, org, access.user_id, "goal_archived", row)


def contribution_view(row: Contribution) -> dict[str, object]:
    return {
        "id": row.id,
        "amount": str(row.amount),
        "date": row.contribution_date,
        "note": row.note,
        "actor_id": row.actor_id,
    }


@router.get("/goals/{record}/contributions")
def contributions(
    org: UUID, record: UUID, db: DB, _access: Read, limit: Limit = 20, offset: Offset = 0
) -> list[dict[str, object]]:
    owned(db, Goal, org, record)
    return [
        contribution_view(row)
        for row in db.scalars(
            select(Contribution)
            .where(
                Contribution.organization_id == org,
                Contribution.goal_id == record,
            )
            .order_by(Contribution.contribution_date.desc(), Contribution.id)
            .limit(limit)
            .offset(offset)
        )
    ]


@router.post("/goals/{record}/contributions", dependencies=writes, status_code=201)
def contribute(
    org: UUID, record: UUID, data: ContributionInput, key: Key, db: DB, access: Write
) -> dict[str, object]:
    goal = owned(db, Goal, org, record)
    previous, signature = operation_key(
        db, org, access.user_id, key, f"contribution:{record}", data
    )
    if previous:
        return contribution_view(owned(db, Contribution, org, previous))
    if goal.archived or goal.status != "active":
        raise rejected(409, "goal_locked")
    if not date(1900, 1, 1) <= data.contribution_date <= today():
        raise rejected(422, "invalid_financial_date")
    saved = goal_totals(db, org, [record]).get(record, ZERO)
    if saved + data.amount >= goal.amount:
        goal.status = "completed"
        audit_event(db, org, access.user_id, "goal_completed", record)
    row = Contribution(
        organization_id=org, goal_id=record, actor_id=access.user_id, **data.model_dump()
    )
    return contribution_view(
        create_record(
            db,
            row,
            access.user_id,
            key,
            signature,
            "goal_contribution_added",
            lambda: evaluate_alerts(db, org, access.user_id, goal.currency),
        )
    )


def scenario_view(row: Scenario, changes: list[Adjustment]) -> dict[str, object]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "currency": row.currency,
        "income_bps": row.income_bps,
        "expense_bps": row.expense_bps,
        "archived": row.archived,
        "adjustments": [
            {
                "id": adjustment.id,
                "label": adjustment.label,
                "kind": adjustment.kind,
                "amount": str(adjustment.amount),
                "event_date": adjustment.event_date,
            }
            for adjustment in changes
        ],
    }


def scenario_changes(db: DB, org: UUID, ids: list[UUID]) -> dict[UUID, list[Adjustment]]:
    changes: dict[UUID, list[Adjustment]] = {}
    for row in db.scalars(
        select(Adjustment)
        .where(
            Adjustment.organization_id == org,
            Adjustment.scenario_id.in_(ids),
        )
        .order_by(Adjustment.event_date, Adjustment.id)
    ):
        changes.setdefault(row.scenario_id, []).append(row)
    return changes


@router.get("/scenarios")
def scenarios(
    org: UUID,
    db: DB,
    _access: Read,
    limit: Limit = 20,
    offset: Offset = 0,
    currency: Currency | None = None,
    include_archived: bool = False,
) -> list[dict[str, object]]:
    lock_organization(db, org, read=True)
    query = select(Scenario).where(Scenario.organization_id == org)
    if currency:
        query = query.where(Scenario.currency == currency)
    if not include_archived:
        query = query.where(Scenario.archived.is_(False))
    rows = list(
        db.scalars(
            query.order_by(Scenario.created_at.desc(), Scenario.id).limit(limit).offset(offset)
        )
    )
    changes = scenario_changes(db, org, [row.id for row in rows])
    return [scenario_view(row, changes.get(row.id, [])) for row in rows]


@router.get("/scenarios/{record}")
def get_scenario(org: UUID, record: UUID, db: DB, _access: Read) -> dict[str, object]:
    lock_organization(db, org, read=True)
    row = owned(db, Scenario, org, record)
    return scenario_view(row, scenario_changes(db, org, [record]).get(record, []))


@router.post("/scenarios", dependencies=writes, status_code=201)
def create_scenario(
    org: UUID, data: ScenarioInput, key: Key, db: DB, access: Write
) -> dict[str, object]:
    previous, signature = operation_key(db, org, access.user_id, key, "scenario_created", data)
    if previous:
        return get_scenario(org, previous, db, access)
    row = Scenario(organization_id=org, **data.model_dump(exclude={"adjustments"}))
    db.add(row)
    db.flush()
    db.add_all(
        Adjustment(organization_id=org, scenario_id=row.id, **item.model_dump())
        for item in data.adjustments
    )
    create_record(db, row, access.user_id, key, signature, "scenario_created")
    return get_scenario(org, row.id, db, access)


@router.put("/scenarios/{record}", dependencies=writes)
def update_scenario(
    org: UUID, record: UUID, data: ScenarioInput, db: DB, access: Write
) -> dict[str, object]:
    row = owned(db, Scenario, org, record)
    if row.archived:
        raise rejected(409, "planning_record_archived")
    for field, value in data.model_dump(exclude={"adjustments"}).items():
        setattr(row, field, value)
    db.execute(
        delete(Adjustment).where(
            Adjustment.organization_id == org, Adjustment.scenario_id == record
        )
    )
    db.add_all(
        Adjustment(organization_id=org, scenario_id=record, **item.model_dump())
        for item in data.adjustments
    )
    audit_commit(db, org, access.user_id, "scenario_updated", row)
    return get_scenario(org, record, db, access)


@router.delete("/scenarios/{record}", dependencies=writes, status_code=204)
def archive_scenario(org: UUID, record: UUID, db: DB, access: Write) -> None:
    row = owned(db, Scenario, org, record)
    if not row.archived:
        row.archived = True
        audit_commit(db, org, access.user_id, "scenario_archived", row)


def movement_view(row: PlannedMovement) -> dict[str, object]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "currency": row.currency,
        "direction": row.direction,
        "date": row.event_date,
        "amount": str(row.amount),
        "archived": row.archived,
    }


@router.get("/planned-movements")
def movements(
    org: UUID,
    db: DB,
    _access: Read,
    limit: Limit = 20,
    offset: Offset = 0,
    currency: Currency | None = None,
    include_archived: bool = False,
) -> list[dict[str, object]]:
    query = select(PlannedMovement).where(PlannedMovement.organization_id == org)
    if currency:
        query = query.where(PlannedMovement.currency == currency)
    if not include_archived:
        query = query.where(PlannedMovement.archived.is_(False))
    return [
        movement_view(row)
        for row in db.scalars(
            query.order_by(
                PlannedMovement.event_date,
                PlannedMovement.id,
            )
            .limit(limit)
            .offset(offset)
        )
    ]


@router.post("/planned-movements", dependencies=writes, status_code=201)
def create_movement(
    org: UUID, data: MovementInput, key: Key, db: DB, access: Write
) -> dict[str, object]:
    previous, signature = operation_key(
        db, org, access.user_id, key, "planned_movement_created", data
    )
    if previous:
        return movement_view(owned(db, PlannedMovement, org, previous))
    if data.event_date <= today():
        raise rejected(422, "invalid_financial_date")
    row = PlannedMovement(organization_id=org, **data.model_dump())
    return movement_view(
        create_record(db, row, access.user_id, key, signature, "planned_movement_created")
    )


@router.delete("/planned-movements/{record}", dependencies=writes, status_code=204)
def archive_movement(org: UUID, record: UUID, db: DB, access: Write) -> None:
    row = owned(db, PlannedMovement, org, record)
    if not row.archived:
        row.archived = True
        audit_commit(db, org, access.user_id, "planned_movement_archived", row)


@router.get("/projections")
def cash_projection(
    org: UUID,
    db: DB,
    _access: Read,
    currency: Currency = "USD",
    days: Literal["30", "60", "90"] = "30",
    scenario_id: UUID | None = None,
) -> dict[str, object]:
    lock_organization(db, org, read=True)
    scenario = owned(db, Scenario, org, scenario_id) if scenario_id else None
    if scenario and (scenario.archived or scenario.currency != currency):
        raise rejected(409, "scenario_unavailable")
    return projection(db, org, currency, today(), int(days), scenario)


@router.get("/calendar")
def calendar(
    org: UUID,
    db: DB,
    _access: Read,
    month: str = Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$"),
    currency: Currency = "USD",
    limit: Limit = 100,
    offset: Offset = 0,
    source: Literal["actual", "planned", "recurring", "goal"] | None = None,
) -> dict[str, object]:
    try:
        start = date.fromisoformat(f"{month}-01")
    except ValueError as error:
        raise rejected(422, "invalid_planning_period") from error
    start, end = period_bounds(start, None, "monthly")
    lock_organization(db, org, read=True)
    events: list[tuple[date, str, str, Decimal, str]] = []
    if source in (None, "actual"):
        events.extend(
            (row.date, row.description, row.direction, row.amount, "actual")
            for row in db.scalars(
                select(Entry)
                .where(
                    Entry.organization_id == org,
                    Entry.currency == currency,
                    Entry.cancelled_at.is_(None),
                    Entry.date.between(start, min(end, today())),
                )
                .order_by(Entry.date, Entry.description, Entry.id)
                .limit(limit + offset + 1)
            )
        )
    if source in (None, "planned", "recurring"):
        events.extend(
            item
            for item in future_events(
                db,
                org,
                currency,
                max(start, today() + timedelta(days=1)),
                end,
            )
            if source is None or item[4] == source
        )
    if source in (None, "goal"):
        events.extend(
            (row.due_date, row.name, "goal", row.amount, "goal")
            for row in db.scalars(
                select(Goal)
                .where(
                    Goal.organization_id == org,
                    Goal.currency == currency,
                    Goal.archived.is_(False),
                    Goal.status == "active",
                    Goal.due_date.between(start, end),
                )
                .order_by(Goal.due_date, Goal.name, Goal.id)
                .limit(limit + offset + 1)
            )
        )
    events.sort(key=lambda item: (item[0], item[1], item[4]))
    return {
        "items": [
            {
                "date": day,
                "label": label,
                "direction": direction,
                "amount": str(amount),
                "source": kind,
            }
            for day, label, direction, amount, kind in events[offset : offset + limit]
        ],
        "more": len(events) > offset + limit,
        "currency": currency,
    }
