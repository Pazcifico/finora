from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.finance_api import Key, Limit, Offset, Read, Write
from app.finance_schemas import Currency
from app.finance_service import audit_event, create_record, operation_key, owned
from app.identity_models import utcnow
from app.identity_security import DB, protect_write, rejected
from app.planning_alert_service import evaluate_alerts
from app.planning_models import Alert, AlertRule
from app.planning_schemas import AlertRuleInput
from app.planning_service import ZERO

router = APIRouter(prefix="/api/v1/organizations/{org}/finance", tags=["planning alerts"])
writes = [Depends(protect_write)]


def rule_view(rule: AlertRule) -> dict[str, object]:
    return {
        "id": rule.id,
        "kind": rule.kind,
        "currency": rule.currency,
        "threshold": str(rule.threshold),
        "active": rule.active,
    }


def validate_rule(data: AlertRuleInput) -> None:
    value = data.threshold
    if data.kind == "budget_near" and not ZERO < value < 100:
        raise rejected(422, "invalid_alert_threshold")
    if data.kind in ("budget_reached", "budget_over") and value != 100:
        raise rejected(422, "invalid_alert_threshold")
    if data.kind == "goal_complete" and value != ZERO:
        raise rejected(422, "invalid_alert_threshold")
    if data.kind == "goal_due" and (value != value.to_integral_value() or not ZERO <= value <= 365):
        raise rejected(422, "invalid_alert_threshold")


@router.get("/alert-rules")
def rules(
    org: UUID, db: DB, _access: Read, limit: Limit = 50, offset: Offset = 0
) -> list[dict[str, object]]:
    return [
        rule_view(row)
        for row in db.scalars(
            select(AlertRule)
            .where(
                AlertRule.organization_id == org,
            )
            .order_by(AlertRule.currency, AlertRule.kind)
            .limit(limit)
            .offset(offset)
        )
    ]


@router.post("/alert-rules", dependencies=writes, status_code=201)
def create_rule(
    org: UUID, data: AlertRuleInput, key: Key, db: DB, access: Write
) -> dict[str, object]:
    previous, signature = operation_key(db, org, access.user_id, key, "alert_rule_created", data)
    if previous:
        return rule_view(owned(db, AlertRule, org, previous))
    validate_rule(data)
    if db.scalar(
        select(AlertRule.id).where(
            AlertRule.organization_id == org,
            AlertRule.kind == data.kind,
            AlertRule.currency == data.currency,
        )
    ):
        raise rejected(409, "alert_rule_exists")
    row = AlertRule(organization_id=org, **data.model_dump())
    return rule_view(
        create_record(
            db,
            row,
            access.user_id,
            key,
            signature,
            "alert_rule_created",
            lambda: evaluate_alerts(db, org, access.user_id, row.currency),
        )
    )


@router.put("/alert-rules/{record}", dependencies=writes)
def update_rule(
    org: UUID, record: UUID, data: AlertRuleInput, db: DB, access: Write
) -> dict[str, object]:
    row = owned(db, AlertRule, org, record)
    validate_rule(data)
    if data.kind != row.kind or data.currency != row.currency:
        raise rejected(409, "alert_rule_locked")
    if row.threshold != data.threshold or row.active != data.active:
        row.breached = False
    row.threshold, row.active = data.threshold, data.active
    audit_event(db, org, access.user_id, "alert_rule_updated", record)
    db.flush()
    evaluate_alerts(db, org, access.user_id, row.currency)
    db.commit()
    return rule_view(row)


@router.get("/alerts")
def alerts(
    org: UUID,
    db: DB,
    _access: Read,
    limit: Limit = 20,
    offset: Offset = 0,
    currency: Currency | None = None,
    status: Literal["all", "unread", "read"] = "all",
) -> list[dict[str, object]]:
    query = select(Alert).where(Alert.organization_id == org)
    if currency:
        query = query.where(Alert.currency == currency)
    if status == "unread":
        query = query.where(Alert.read_at.is_(None))
    elif status == "read":
        query = query.where(Alert.read_at.is_not(None))
    return [
        {
            "id": row.id,
            "kind": row.kind,
            "currency": row.currency,
            "label": row.label,
            "subject_id": row.subject_id,
            "created_at": row.created_at,
            "read_at": row.read_at,
        }
        for row in db.scalars(
            query.order_by(Alert.created_at.desc(), Alert.id).limit(limit).offset(offset)
        )
    ]


@router.post("/alerts/{record}/read", dependencies=writes, status_code=204)
def mark_read(org: UUID, record: UUID, db: DB, access: Write) -> None:
    row = owned(db, Alert, org, record)
    if row.read_at is None:
        row.read_at = utcnow()
        audit_event(db, org, access.user_id, "alert_read", row.id)
        db.commit()


@router.post("/alerts/evaluate", dependencies=writes)
def evaluate(org: UUID, db: DB, access: Write, currency: Currency = "USD") -> dict[str, int]:
    created = evaluate_alerts(db, org, access.user_id, currency)
    db.commit()
    return {"created": created}
