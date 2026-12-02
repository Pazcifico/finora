from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import func, select, update
from sqlalchemy.sql.elements import ColumnElement

from app.api_v1 import membership
from app.finance_models import Account, Category, Entry, FinanceAudit, Rule, Transfer
from app.finance_schemas import (
    AccountEdit,
    AccountInput,
    AccountView,
    CategoryEdit,
    CategoryInput,
    CategoryView,
    Currency,
    Direction,
    EntryInput,
    EntryView,
    RuleInput,
    RuleStatus,
    RuleView,
    TransferInput,
    TransferView,
)
from app.finance_service import (
    audit_event,
    balances,
    create_record,
    lock_organization,
    next_occurrence,
    operation_key,
    owned,
)
from app.identity_models import Membership, utcnow
from app.identity_security import DB, CurrentSession, protect_write, rejected
from app.planning_alert_service import evaluate_alerts

router = APIRouter(prefix="/api/v1/organizations/{org}/finance", tags=["finance"])
writes = [Depends(protect_write)]
Key = Annotated[UUID, Header(alias="Idempotency-Key")]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


def reader(org: UUID, db: DB, session: CurrentSession) -> Membership:
    return membership(db, session.user_id, org)


def writer(org: UUID, db: DB, session: CurrentSession) -> Membership:
    access = membership(db, session.user_id, org)
    if access.role == "member":
        raise rejected(403, "forbidden")
    lock_organization(db, org)
    return access


Read = Annotated[Membership, Depends(reader)]
Write = Annotated[Membership, Depends(writer)]


def today() -> date:
    return utcnow().date()


def account(db: DB, org: UUID, key: UUID) -> Account:
    row = owned(db, Account, org, key)
    if row.archived:
        raise rejected(409, "account_archived")
    return row


def category(db: DB, org: UUID, key: UUID, direction: str) -> Category:
    row = owned(db, Category, org, key)
    if row.archived or row.direction != direction:
        raise rejected(409, "category_unavailable")
    return row


def valid_date(value: date) -> None:
    if not date(1900, 1, 1) <= value <= today():
        raise rejected(422, "invalid_financial_date")


def pause_linked_rules(db: DB, org: UUID, actor: UUID, match: ColumnElement[bool]) -> None:
    changed = db.scalars(
        update(Rule)
        .where(Rule.organization_id == org, Rule.active.is_(True), match)
        .values(active=False)
        .returning(Rule.id)
    )
    for rule_id in changed:
        audit_event(db, org, actor, "recurrence_paused_by_archive", rule_id)


@router.get("/accounts")
def accounts(
    org: UUID, db: DB, _access: Read, limit: Limit = 50, offset: Offset = 0
) -> list[dict[str, object]]:
    return balances(db, org, today(), limit=limit, offset=offset)


@router.post("/accounts", response_model=AccountView, status_code=201, dependencies=writes)
def create_account(org: UUID, data: AccountInput, key: Key, db: DB, access: Write) -> Account:
    previous, signature = operation_key(db, org, access.user_id, key, "account_created", data)
    if previous:
        return owned(db, Account, org, previous)
    row = Account(organization_id=org, **data.model_dump())
    return create_record(
        db,
        row,
        access.user_id,
        key,
        signature,
        "account_created",
        lambda: evaluate_alerts(db, org, access.user_id, row.currency),
    )


@router.put("/accounts/{key}", response_model=AccountView, dependencies=writes)
def edit_account(org: UUID, key: UUID, data: AccountEdit, db: DB, access: Write) -> Account:
    row = account(db, org, key)
    row.name, row.kind, row.description = data.name, data.kind, data.description
    audit_event(db, org, access.user_id, "account_updated", key)
    db.commit()
    return row


@router.delete("/accounts/{key}", status_code=204, dependencies=writes)
def archive_account(org: UUID, key: UUID, db: DB, access: Write) -> None:
    row = owned(db, Account, org, key)
    if row.archived:
        return
    row.archived = True
    pause_linked_rules(db, org, access.user_id, Rule.account_id == key)
    audit_event(db, org, access.user_id, "account_archived", key)
    db.commit()


@router.get("/categories", response_model=list[CategoryView])
def categories(
    org: UUID, db: DB, _access: Read, limit: Limit = 50, offset: Offset = 0
) -> list[Category]:
    return list(
        db.scalars(
            select(Category)
            .where(Category.organization_id == org)
            .order_by(
                Category.name,
                Category.id,
            )
            .limit(limit)
            .offset(offset)
        )
    )


def ensure_category_name(db: DB, org: UUID, direction: str, name: str, key: UUID | None) -> None:
    search = select(Category.id).where(
        Category.organization_id == org,
        Category.direction == direction,
        func.lower(Category.name) == name.lower(),
    )
    if key is not None:
        search = search.where(Category.id != key)
    if db.scalar(search) is not None:
        raise rejected(409, "category_name_conflict")


@router.post("/categories", response_model=CategoryView, status_code=201, dependencies=writes)
def create_category(org: UUID, data: CategoryInput, key: Key, db: DB, access: Write) -> Category:
    previous, signature = operation_key(db, org, access.user_id, key, "category_created", data)
    if previous:
        return owned(db, Category, org, previous)
    ensure_category_name(db, org, data.direction, data.name, None)
    row = Category(organization_id=org, **data.model_dump())
    return create_record(db, row, access.user_id, key, signature, "category_created")


@router.put("/categories/{key}", response_model=CategoryView, dependencies=writes)
def edit_category(org: UUID, key: UUID, data: CategoryEdit, db: DB, access: Write) -> Category:
    row = owned(db, Category, org, key)
    if row.archived:
        raise rejected(409, "category_unavailable")
    ensure_category_name(db, org, row.direction, data.name, key)
    row.name, row.icon, row.color = data.name, data.icon, data.color
    audit_event(db, org, access.user_id, "category_updated", key)
    db.commit()
    return row


@router.delete("/categories/{key}", status_code=204, dependencies=writes)
def archive_category(org: UUID, key: UUID, db: DB, access: Write) -> None:
    row = owned(db, Category, org, key)
    if row.archived:
        return
    row.archived = True
    pause_linked_rules(db, org, access.user_id, Rule.category_id == key)
    audit_event(db, org, access.user_id, "category_archived", key)
    db.commit()


@router.get("/transactions")
def entries(
    org: UUID,
    db: DB,
    _access: Read,
    limit: Limit = 20,
    offset: Offset = 0,
    currency: Currency | None = None,
    direction: Direction | None = None,
    category_id: UUID | None = None,
    account_id: UUID | None = None,
    start: date | None = None,
    end: date | None = None,
    search: Annotated[str, Query(max_length=100)] = "",
    sort: Literal["newest", "oldest", "largest", "smallest"] = "newest",
    include_cancelled: bool = False,
) -> dict[str, object]:
    if start and end and start > end:
        raise rejected(422, "invalid_date_range")
    if account_id:
        owned(db, Account, org, account_id)
    if category_id:
        owned(db, Category, org, category_id)
    query = select(Entry).where(Entry.organization_id == org)
    for column, value in (
        (Entry.currency, currency),
        (Entry.direction, direction),
        (Entry.category_id, category_id),
        (Entry.account_id, account_id),
    ):
        if value is not None:
            query = query.where(column == value)
    if start:
        query = query.where(Entry.date >= start)
    if end:
        query = query.where(Entry.date <= end)
    if search:
        query = query.where(Entry.description.icontains(search, autoescape=True))
    if not include_cancelled:
        query = query.where(Entry.cancelled_at.is_(None))
    lock_organization(db, org, read=True)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    if currency is None and sort in ("largest", "smallest"):
        query = query.order_by(Entry.currency)
    match sort:
        case "largest":
            query = query.order_by(Entry.amount.desc())
        case "smallest":
            query = query.order_by(Entry.amount.asc())
        case "oldest":
            query = query.order_by(Entry.date.asc())
        case _:
            query = query.order_by(Entry.date.desc())
    rows = db.scalars(query.order_by(Entry.created_at.desc(), Entry.id).limit(limit).offset(offset))
    return {
        "items": [EntryView.model_validate(row).model_dump(mode="json") for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/transactions/{key}", response_model=EntryView)
def get_entry(org: UUID, key: UUID, db: DB, _access: Read) -> Entry:
    return owned(db, Entry, org, key)


@router.post("/transactions", response_model=EntryView, status_code=201, dependencies=writes)
def create_entry(org: UUID, data: EntryInput, key: Key, db: DB, access: Write) -> Entry:
    previous, signature = operation_key(db, org, access.user_id, key, "transaction_created", data)
    if previous:
        return owned(db, Entry, org, previous)
    valid_date(data.date)
    ledger = account(db, org, data.account_id)
    category(db, org, data.category_id, data.direction)
    row = Entry(
        organization_id=org, actor_id=access.user_id, currency=ledger.currency, **data.model_dump()
    )
    return create_record(
        db,
        row,
        access.user_id,
        key,
        signature,
        "transaction_created",
        lambda: evaluate_alerts(db, org, access.user_id, row.currency),
    )


@router.put("/transactions/{key}", response_model=EntryView, dependencies=writes)
def edit_entry(org: UUID, key: UUID, data: EntryInput, db: DB, access: Write) -> Entry:
    row = owned(db, Entry, org, key)
    if row.cancelled_at:
        raise rejected(409, "transaction_cancelled")
    valid_date(data.date)
    ledger = account(db, org, data.account_id)
    if row.currency != ledger.currency:
        raise rejected(422, "invalid_currency_change")
    category(db, org, data.category_id, data.direction)
    for field, value in data.model_dump().items():
        setattr(row, field, value)
    row.updated_at = utcnow()
    audit_event(db, org, access.user_id, "transaction_updated", key)
    db.flush()
    evaluate_alerts(db, org, access.user_id, row.currency)
    db.commit()
    return row


@router.delete("/transactions/{key}", status_code=204, dependencies=writes)
def cancel_entry(org: UUID, key: UUID, db: DB, access: Write) -> None:
    row = owned(db, Entry, org, key)
    if row.cancelled_at:
        return
    row.updated_at = row.cancelled_at = utcnow()
    audit_event(db, org, access.user_id, "transaction_cancelled", key)
    db.flush()
    evaluate_alerts(db, org, access.user_id, row.currency)
    db.commit()


@router.get("/transfers", response_model=list[TransferView])
def transfers(
    org: UUID, db: DB, _access: Read, limit: Limit = 20, offset: Offset = 0
) -> list[Transfer]:
    return list(
        db.scalars(
            select(Transfer)
            .where(Transfer.organization_id == org)
            .order_by(
                Transfer.date.desc(),
                Transfer.created_at.desc(),
                Transfer.id,
            )
            .limit(limit)
            .offset(offset)
        )
    )


@router.post("/transfers", response_model=TransferView, status_code=201, dependencies=writes)
def create_transfer(org: UUID, data: TransferInput, key: Key, db: DB, access: Write) -> Transfer:
    previous, signature = operation_key(db, org, access.user_id, key, "transfer_created", data)
    if previous:
        return owned(db, Transfer, org, previous)
    valid_date(data.date)
    source = account(db, org, data.source_id)
    target = account(db, org, data.destination_id)
    if source.id == target.id or source.currency != target.currency:
        raise rejected(422, "invalid_transfer_accounts")
    row = Transfer(
        organization_id=org, currency=source.currency, actor_id=access.user_id, **data.model_dump()
    )
    return create_record(db, row, access.user_id, key, signature, "transfer_created")


@router.delete("/transfers/{key}", status_code=204, dependencies=writes)
def cancel_transfer(org: UUID, key: UUID, db: DB, access: Write) -> None:
    row = owned(db, Transfer, org, key)
    if row.cancelled_at:
        return
    row.cancelled_at = utcnow()
    audit_event(db, org, access.user_id, "transfer_cancelled", key)
    db.commit()


@router.get("/recurrences", response_model=list[RuleView])
def rules(org: UUID, db: DB, _access: Read, limit: Limit = 20, offset: Offset = 0) -> list[Rule]:
    return list(
        db.scalars(
            select(Rule)
            .where(Rule.organization_id == org)
            .order_by(
                Rule.next_date,
                Rule.id,
            )
            .limit(limit)
            .offset(offset)
        )
    )


@router.post("/recurrences", response_model=RuleView, status_code=201, dependencies=writes)
def create_rule(org: UUID, data: RuleInput, key: Key, db: DB, access: Write) -> Rule:
    previous, signature = operation_key(db, org, access.user_id, key, "recurrence_created", data)
    if previous:
        return owned(db, Rule, org, previous)
    if not date(1900, 1, 1) <= data.start_date <= date(9000, 1, 1) or (
        data.end_date and data.end_date < data.start_date
    ):
        raise rejected(422, "invalid_date_range")
    ledger = account(db, org, data.account_id)
    category(db, org, data.category_id, data.direction)
    row = Rule(
        organization_id=org,
        currency=ledger.currency,
        actor_id=access.user_id,
        next_date=data.start_date,
        **data.model_dump(),
    )
    return create_record(db, row, access.user_id, key, signature, "recurrence_created")


@router.patch("/recurrences/{key}", response_model=RuleView, dependencies=writes)
def update_rule(org: UUID, key: UUID, data: RuleStatus, db: DB, access: Write) -> Rule:
    row = owned(db, Rule, org, key)
    if row.active == data.active:
        return row
    if data.active:
        account(db, org, row.account_id)
        category(db, org, row.category_id, row.direction)
        if row.end_date and row.next_date > row.end_date:
            raise rejected(409, "recurrence_finished")
    row.active = data.active
    audit_event(db, org, access.user_id, "recurrence_updated", key)
    db.commit()
    return row


@router.post("/recurrences/process", dependencies=writes)
def process_rules(org: UUID, db: DB, access: Write) -> dict[str, int]:
    now = today()
    due = db.scalars(
        select(Rule)
        .join(Account, Account.id == Rule.account_id)
        .join(
            Category,
            Category.id == Rule.category_id,
        )
        .where(
            Rule.organization_id == org,
            Rule.active.is_(True),
            Rule.next_date <= now,
            Account.archived.is_(False),
            Category.archived.is_(False),
        )
        .order_by(
            Rule.next_date,
            Rule.id,
        )
        .limit(100)
    )
    count = 0
    currencies: set[str] = set()
    for rule in due:
        while rule.active and rule.next_date <= now and count < 100:
            posted = Entry(
                organization_id=org,
                actor_id=access.user_id,
                currency=rule.currency,
                description=rule.description,
                amount=rule.amount,
                direction=rule.direction,
                account_id=rule.account_id,
                category_id=rule.category_id,
                date=rule.next_date,
                rule_id=rule.id,
                occurrence_date=rule.next_date,
            )
            db.add(posted)
            db.flush()
            audit_event(db, org, access.user_id, "recurrence_posted", posted.id)
            count += 1
            currencies.add(rule.currency)
            rule.next_date = next_occurrence(rule.next_date, rule.start_date, rule.frequency)
            if rule.end_date and rule.next_date > rule.end_date:
                rule.active = False
        if count >= 100:
            break
    db.flush()
    for currency in sorted(currencies):
        evaluate_alerts(db, org, access.user_id, currency)
    db.commit()
    return {"posted": count}


@router.get("/audit")
def financial_audit(
    org: UUID, db: DB, access: Read, limit: Limit = 20, offset: Offset = 0
) -> list[dict[str, object]]:
    if access.role != "owner":
        raise rejected(403, "forbidden")
    return [
        {
            "id": row.id,
            "actor_id": row.actor_id,
            "resource_id": row.resource_id,
            "action": row.action,
            "created_at": row.created_at,
        }
        for row in db.scalars(
            select(FinanceAudit)
            .where(FinanceAudit.organization_id == org)
            .order_by(FinanceAudit.created_at.desc(), FinanceAudit.id)
            .limit(limit)
            .offset(offset)
        )
    ]


@router.get("/dashboard")
def dashboard(
    org: UUID,
    db: DB,
    _access: Read,
    currency: Currency = "USD",
    days: Literal["30", "90", "180"] = "30",
) -> dict[str, object]:
    return dashboard_data(org, db, currency, int(days))


@router.get("/dashboard/{projection}")
def dashboard_projection(
    org: UUID,
    db: DB,
    _access: Read,
    projection: Literal["flow", "categories"],
    currency: Currency = "USD",
    days: Literal["30", "90", "180"] = "30",
) -> dict[str, object]:
    return dashboard_data(org, db, currency, int(days), projection)


def spending(
    org: UUID,
    db: DB,
    currency: str,
    start: date,
    end: date,
) -> list[dict[str, object]]:
    split = db.execute(
        select(Category.id, Category.name, Category.color, func.sum(Entry.amount))
        .join(Category, Category.id == Entry.category_id)
        .where(
            Entry.organization_id == org,
            Entry.currency == currency,
            Entry.cancelled_at.is_(None),
            Entry.direction == "expense",
            Entry.date.between(start, end),
        )
        .group_by(Category.id, Category.name, Category.color)
        .order_by(func.sum(Entry.amount).desc(), Category.id)
    )
    return [
        {"id": key, "name": name, "color": color, "amount": str(value)}
        for key, name, color, value in split
    ]


def dashboard_data(
    org: UUID,
    db: DB,
    currency: str,
    horizon: int,
    projection: str | None = None,
) -> dict[str, object]:
    lock_organization(db, org, read=True)
    end = today()
    start = end - timedelta(days=horizon - 1)
    if projection == "categories":
        return {"currency": currency, "categories": spending(org, db, currency, start, end)}
    prior = start if projection == "flow" else start - timedelta(days=horizon)
    scope = (Entry.organization_id == org, Entry.currency == currency, Entry.cancelled_at.is_(None))
    daily = db.execute(
        select(Entry.date, Entry.direction, func.sum(Entry.amount))
        .where(
            *scope,
            Entry.date.between(prior, end),
        )
        .group_by(Entry.date, Entry.direction)
    )
    zero = Decimal("0.00")
    totals = {"income": zero, "expense": zero}
    previous = totals.copy()
    buckets = [{"income": zero, "expense": zero} for _ in range(6)]
    for day, direction, value in daily:
        if day < start:
            previous[direction] += value
        else:
            totals[direction] += value
            buckets[(day - start).days // (horizon // 6)][direction] += value
    flow = [
        {
            "date": start + timedelta(days=i * (horizon // 6)),
            "end": start + timedelta(days=(i + 1) * (horizon // 6) - 1),
            **{k: str(v) for k, v in bucket.items()},
        }
        for i, bucket in enumerate(buckets)
    ]
    if projection == "flow":
        return {"currency": currency, "flow": flow}
    recent = db.scalars(
        select(Entry)
        .where(*scope, Entry.date.between(start, end))
        .order_by(
            Entry.date.desc(),
            Entry.created_at.desc(),
            Entry.id,
        )
        .limit(5)
    )
    distribution = balances(db, org, end, currency)
    return {
        "currency": currency,
        "balance": str(sum((Decimal(str(r["balance"])) for r in distribution), zero)),
        "totals": {
            **{k: str(v) for k, v in totals.items()},
            "net": str(totals["income"] - totals["expense"]),
        },
        "previous": {
            **{k: str(v) for k, v in previous.items()},
            "net": str(previous["income"] - previous["expense"]),
        },
        "flow": flow,
        "categories": spending(org, db, currency, start, end),
        "recent": [EntryView.model_validate(row).model_dump(mode="json") for row in recent],
        "accounts": distribution,
    }
