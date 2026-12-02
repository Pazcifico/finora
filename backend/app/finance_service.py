from calendar import monthrange
from collections.abc import Callable
from datetime import date, timedelta
from hashlib import sha256
from typing import TypeVar
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import case, func, select, union_all
from sqlalchemy.orm import Session

from app.finance_models import (
    Account,
    Category,
    Entry,
    FinanceAudit,
    FinanceRequest,
    Owned,
    Transfer,
)
from app.identity_models import Organization
from app.identity_security import rejected

T = TypeVar("T", bound=Owned)
DEFAULTS = (
    ("Sales", "income", "briefcase", "#08775d"),
    ("Services", "income", "wallet", "#365b86"),
    ("Operations", "expense", "home", "#365b86"),
    ("Software", "expense", "card", "#657eab"),
    ("Marketing", "expense", "briefcase", "#08775d"),
    ("Team", "expense", "tag", "#536579"),
)


def seed_categories(db: Session, org: UUID) -> None:
    for name, direction, icon, color in DEFAULTS:
        db.add(
            Category(organization_id=org, name=name, direction=direction, icon=icon, color=color)
        )


def owned(db: Session, model: type[T], org: UUID, key: UUID) -> T:
    row = db.scalar(select(model).where(model.organization_id == org, model.id == key))
    if row is None:
        raise rejected(404, "financial_resource_not_found")
    return row


def lock_organization(db: Session, org: UUID, *, read: bool = False) -> None:
    db.execute(select(Organization.id).where(Organization.id == org).with_for_update(read=read))


def audit_event(db: Session, org: UUID, actor: UUID, action: str, resource: UUID) -> None:
    db.add(
        FinanceAudit(
            organization_id=org,
            actor_id=actor,
            action=action,
            resource_id=resource,
        )
    )


def operation_key(
    db: Session,
    org: UUID,
    actor: UUID,
    key: UUID,
    action: str,
    data: BaseModel,
) -> tuple[UUID | None, str]:
    fingerprint = sha256(f"{action}:{data.model_dump_json()}".encode()).hexdigest()
    existing = db.scalar(
        select(FinanceRequest).where(
            FinanceRequest.organization_id == org,
            FinanceRequest.actor_id == actor,
            FinanceRequest.key == key,
        )
    )
    if existing is not None and existing.fingerprint != fingerprint:
        raise rejected(409, "idempotency_conflict")
    return (existing.resource_id if existing else None), fingerprint


def create_record(
    db: Session,
    row: T,
    actor: UUID,
    key: UUID,
    fingerprint: str,
    action: str,
    before_commit: Callable[[], object] | None = None,
) -> T:
    db.add(row)
    db.flush()
    db.add(
        FinanceRequest(
            organization_id=row.organization_id,
            actor_id=actor,
            key=key,
            fingerprint=fingerprint,
            resource_id=row.id,
        )
    )
    audit_event(db, row.organization_id, actor, action, row.id)
    if before_commit is not None:
        before_commit()
    db.commit()
    return row


def next_occurrence(current: date, anchor: date, frequency: str) -> date:
    if frequency == "weekly":
        return current + timedelta(days=7)
    increment = 12 if frequency == "annual" else 1
    year, month = divmod(current.year * 12 + current.month - 1 + increment, 12)
    return date(year, month + 1, min(anchor.day, monthrange(year, month + 1)[1]))


def balances(
    db: Session,
    org: UUID,
    today: date,
    currency: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[dict[str, object]]:
    active_entry = (Entry.organization_id == org, Entry.cancelled_at.is_(None), Entry.date <= today)
    active_transfer = (
        Transfer.organization_id == org,
        Transfer.cancelled_at.is_(None),
        Transfer.date <= today,
    )
    moves = union_all(
        select(
            Entry.account_id.label("account"),
            case(
                (Entry.direction == "income", Entry.amount),
                else_=-Entry.amount,
            ).label("amount"),
        ).where(*active_entry),
        select(Transfer.source_id, -Transfer.amount).where(*active_transfer),
        select(Transfer.destination_id, Transfer.amount).where(*active_transfer),
    ).subquery()
    totals = (
        select(moves.c.account, func.sum(moves.c.amount).label("delta"))
        .group_by(
            moves.c.account,
        )
        .subquery()
    )
    query = (
        select(Account, (Account.opening_balance + func.coalesce(totals.c.delta, 0)))
        .outerjoin(
            totals,
            Account.id == totals.c.account,
        )
        .where(Account.organization_id == org)
    )
    if currency:
        query = query.where(Account.currency == currency)
    query = query.order_by(Account.name, Account.id)
    if limit is not None:
        query = query.limit(limit).offset(offset)
    return [
        {
            "id": row.id,
            "name": row.name,
            "kind": row.kind,
            "currency": row.currency,
            "description": row.description,
            "archived": row.archived,
            "opening_balance": str(row.opening_balance),
            "balance": str(balance),
        }
        for row, balance in db.execute(query)
    ]
