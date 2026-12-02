from datetime import timedelta
from threading import BoundedSemaphore
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select

from app.finance_api import Key, Limit, Offset, Read, Write
from app.finance_models import FinanceAudit
from app.finance_service import audit_event, create_record, lock_organization, operation_key, owned
from app.identity_models import Organization, utcnow
from app.identity_security import DB, protect_write, rate_limit, rejected
from app.report_documents import MIME, document
from app.report_models import ReportExport, SavedReport
from app.report_schemas import ExportInput, ReportDocument, ReportFilter, SavedReportInput
from app.report_service import run_report

router = APIRouter(prefix="/api/v1/organizations/{org}/finance/reports", tags=["reports"])
writes = [Depends(protect_write)]
EXPORT_LIMIT = 1000
slots = BoundedSemaphore(2)


def report_revision(db: DB, org: UUID) -> str:
    marker = db.scalar(
        select(FinanceAudit.id)
        .where(
            FinanceAudit.organization_id == org,
            FinanceAudit.action.not_in(
                (
                    "financial_report_exported",
                    "report_saved",
                    "report_updated",
                    "financial_alert_generated",
                    "alert_read",
                )
            ),
        )
        .order_by(FinanceAudit.created_at.desc(), FinanceAudit.id.desc())
        .limit(1)
    )
    return f"{utcnow().date()}:{marker or 'empty'}"


@router.post("/query", response_model=ReportDocument, dependencies=writes)
def query_report(
    org: UUID,
    data: ReportFilter,
    request: Request,
    db: DB,
    _access: Read,
    limit: Limit = 20,
    offset: Offset = 0,
) -> ReportDocument:
    rate_limit(db, request, "report_query", 120)
    lock_organization(db, org, read=True)
    report = ReportDocument.model_validate(run_report(db, org, data, limit, offset))
    report.revision = report_revision(db, org)
    return report


def configuration(row: SavedReport) -> dict[str, object]:
    return {"id": row.id, "name": row.name, "filters": row.filters, "created_at": row.created_at}


@router.get("/saved")
def configurations(
    org: UUID, db: DB, _access: Read, limit: Limit = 20, offset: Offset = 0
) -> list[dict[str, object]]:
    return [
        configuration(row)
        for row in db.scalars(
            select(SavedReport)
            .where(
                SavedReport.organization_id == org,
            )
            .order_by(SavedReport.name, SavedReport.id)
            .limit(limit)
            .offset(offset)
        )
    ]


def validate_saved(db: DB, org: UUID, data: SavedReportInput, record: UUID | None = None) -> None:
    exists = select(SavedReport.id).where(
        SavedReport.organization_id == org, func.lower(SavedReport.name) == data.name.lower()
    )
    if record:
        exists = exists.where(SavedReport.id != record)
    if db.scalar(exists.limit(1)):
        raise rejected(409, "report_name_conflict")
    filters = data.filters
    from app.finance_models import Account, Category
    from app.planning_models import Scenario

    if (
        filters.account_id
        and owned(db, Account, org, filters.account_id).currency != filters.currency
    ):
        raise rejected(422, "report_account_currency_mismatch")
    if filters.category_id:
        owned(db, Category, org, filters.category_id)
    if filters.scenario_id:
        scenario = owned(db, Scenario, org, filters.scenario_id)
        if scenario.archived or scenario.currency != filters.currency:
            raise rejected(409, "scenario_unavailable")


@router.post("/saved", dependencies=writes, status_code=201)
def save_report(
    org: UUID, data: SavedReportInput, key: Key, db: DB, access: Write
) -> dict[str, object]:
    previous, signature = operation_key(db, org, access.user_id, key, "report_saved", data)
    if previous:
        return configuration(owned(db, SavedReport, org, previous))
    validate_saved(db, org, data)
    row = SavedReport(
        organization_id=org,
        owner_id=access.user_id,
        name=data.name,
        filters=data.filters.model_dump(mode="json"),
    )
    return configuration(create_record(db, row, access.user_id, key, signature, "report_saved"))


@router.put("/saved/{record}", dependencies=writes)
def update_report(
    org: UUID, record: UUID, data: SavedReportInput, db: DB, access: Write
) -> dict[str, object]:
    row = owned(db, SavedReport, org, record)
    validate_saved(db, org, data, record)
    row.name, row.filters = data.name, data.filters.model_dump(mode="json")
    audit_event(db, org, access.user_id, "report_updated", record)
    db.commit()
    return configuration(row)


@router.get("/history")
def history(
    org: UUID, db: DB, access: Read, limit: Limit = 20, offset: Offset = 0
) -> list[dict[str, object]]:
    if access.role == "member":
        raise rejected(403, "forbidden")
    statement = select(ReportExport).where(ReportExport.organization_id == org)
    if access.role != "owner":
        statement = statement.where(ReportExport.actor_id == access.user_id)
    return [
        export_view(row)
        for row in db.scalars(
            statement.order_by(
                ReportExport.created_at.desc(),
                ReportExport.id,
            )
            .limit(limit)
            .offset(offset)
        )
    ]


def export_view(row: ReportExport) -> dict[str, object]:
    return {
        "id": row.id,
        "actor_id": row.actor_id,
        "kind": row.kind,
        "format": row.format,
        "status": row.status,
        "filters": row.filters,
        "created_at": row.created_at,
    }


@router.get("/history/{record}")
def get_history(org: UUID, record: UUID, db: DB, access: Read) -> dict[str, object]:
    if access.role == "member":
        raise rejected(403, "forbidden")
    row = owned(db, ReportExport, org, record)
    if access.role != "owner" and row.actor_id != access.user_id:
        raise rejected(404, "financial_resource_not_found")
    return export_view(row)


@router.post("/export", dependencies=writes, response_class=Response)
def export(org: UUID, data: ExportInput, db: DB, access: Write) -> Response:
    if not slots.acquire(blocking=False):
        raise rejected(429, "export_busy")
    try:
        now = utcnow()
        actor = access.user_id
        attempts = (
            db.scalar(
                select(func.count())
                .select_from(ReportExport)
                .where(
                    ReportExport.organization_id == org,
                    ReportExport.actor_id == actor,
                    ReportExport.created_at >= now - timedelta(minutes=5),
                )
            )
            or 0
        )
        if attempts >= 6:
            raise rejected(429, "export_rate_limit")
        name = db.get_one(Organization, org).name
        job = ReportExport(
            organization_id=org,
            actor_id=actor,
            kind=data.filters.kind,
            format=data.format,
            status="processing",
            filters=data.filters.model_dump(mode="json"),
        )
        db.add(job)
        db.flush()
        try:
            if data.revision is not None and data.revision != report_revision(db, org):
                raise rejected(409, "report_snapshot_changed")
            result = ReportDocument.model_validate(
                run_report(db, org, data.filters, EXPORT_LIMIT, 0)
            )
            if result.more:
                raise rejected(413, "export_row_limit")
        except Exception:
            job.status = "failed"
            db.commit()
            raise
        db.commit()
        try:
            content = document(result, name, now, data.format, data.locale)
        except Exception as error:
            job.status = "failed"
            db.commit()
            raise rejected(500, "report_generation_failed") from error
        job.status = "generated"
        audit_event(db, org, actor, "financial_report_exported", job.id)
        db.commit()
        filename = f"finora-{result.kind.replace('_', '-')}-{result.start}.{data.format}"
        return Response(
            content,
            media_type=MIME[data.format],
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        slots.release()
