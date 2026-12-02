import csv
import hashlib
import hmac
import json
from dataclasses import dataclass
from io import StringIO
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import ValidationError
from sqlalchemy import select, tuple_

from app.config import get_settings
from app.finance_api import Read, Write, today
from app.finance_models import Account, Category, Entry
from app.finance_schemas import EntryInput
from app.finance_service import audit_event
from app.identity_models import utcnow
from app.identity_security import DB, protect_write, rejected
from app.planning_alert_service import evaluate_alerts
from app.report_models import LedgerImport
from app.report_schemas import IMPORT_FIELDS, IMPORT_MAX_BYTES, IMPORT_MAX_ROWS, CsvInput

router = APIRouter(prefix="/api/v1/organizations/{org}/finance/imports", tags=["CSV imports"])
writes = [Depends(protect_write)]
BODY_LIMIT = 2 * IMPORT_MAX_BYTES + 4096


async def csv_request(request: Request) -> CsvInput:
    if request.headers.get("content-type", "").split(";")[0].lower() != "application/json":
        raise rejected(415, "import_content_type")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > BODY_LIMIT:
            raise rejected(413, "import_size_limit")
        body.extend(chunk)
    try:
        data = CsvInput.model_validate_json(body)
        if len(data.content.encode("utf-8")) > IMPORT_MAX_BYTES:
            raise rejected(413, "import_size_limit")
    except (ValidationError, UnicodeError) as error:
        raise rejected(422, "invalid_import_request") from error
    return data


Incoming = Annotated[CsvInput, Depends(csv_request)]


@dataclass
class Candidate:
    line: int
    currency: str
    entry: EntryInput | None
    errors: list[str]


def fingerprint(data: CsvInput) -> str:
    canonical = json.dumps(
        {"content": data.content, "mapping": data.mapping, "delimiter": data.delimiter},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def preview_signature(org: str, actor: str, payload: str, expiry: str) -> str:
    message = f"finora.csv-preview.v1:{org}:{actor}:{payload}:{expiry}"
    return hmac.new(
        get_settings().secret_key.encode(), message.encode(), hashlib.sha256
    ).hexdigest()


def validate_token(token: str | None, org: str, actor: str, payload: str) -> None:
    expiry, _separator, value = (token or "").partition(".")
    if (
        not expiry.isascii()
        or not expiry.isdecimal()
        or len(expiry) != 10
        or int(expiry) < int(utcnow().timestamp())
        or not hmac.compare_digest(
            preview_signature(org, actor, payload, expiry).encode(), value.encode()
        )
    ):
        raise rejected(409, "import_preview_required")


def parsed_candidates(data: CsvInput) -> list[Candidate]:
    output: list[Candidate] = []
    try:
        content = data.content.removeprefix("\ufeff")
        if "\x00" in content:
            raise rejected(422, "invalid_csv")
        lines = csv.reader(StringIO(content, newline=""), delimiter=data.delimiter, strict=True)
        columns = next(lines, [])
        if (
            not columns
            or len(columns) > 32
            or any(not value or len(value) > 100 for value in columns)
            or len(set(columns)) != len(columns)
            or not set(data.mapping.values()) <= set(columns)
        ):
            raise rejected(422, "invalid_csv_headers")
        indexes = {field: columns.index(name) for field, name in data.mapping.items()}
        for row in lines:
            if not row or not any(value.strip() for value in row):
                continue
            if len(output) >= IMPORT_MAX_ROWS:
                raise rejected(413, "import_row_limit")
            number = lines.line_num
            if len(row) != len(columns):
                output.append(Candidate(number, "", None, ["csv_columns"]))
                continue
            values = {field: row[index].strip() for field, index in indexes.items()}
            currency = values.pop("currency")
            errors = [] if currency in ("USD", "BRL", "EUR") else ["invalid_currency"]
            try:
                entry = EntryInput.model_validate(values)
                if not 1900 <= entry.date.year or entry.date > today():
                    errors.append("invalid_financial_date")
            except ValidationError as error:
                entry = None
                errors.extend(
                    f"invalid_{issue['loc'][0]}" for issue in error.errors() if issue["loc"]
                )
            output.append(Candidate(number, currency, entry, errors))
    except csv.Error as error:
        raise rejected(422, "invalid_csv") from error
    if not output:
        raise rejected(422, "empty_csv")
    return output


def match_key(entry: EntryInput) -> tuple[object, ...]:
    return (
        entry.account_id,
        entry.category_id,
        entry.direction,
        entry.date,
        entry.amount,
        entry.description,
    )


def validate_candidates(db: DB, tenant: UUID, data: CsvInput) -> list[Candidate]:
    rows = parsed_candidates(data)
    valid = [row.entry for row in rows if row.entry is not None and not row.errors]
    accounts = {
        row.id: row
        for row in db.scalars(
            select(Account).where(
                Account.organization_id == tenant,
                Account.id.in_({entry.account_id for entry in valid}),
            )
        )
    }
    categories = {
        row.id: row
        for row in db.scalars(
            select(Category).where(
                Category.organization_id == tenant,
                Category.id.in_({entry.category_id for entry in valid}),
            )
        )
    }
    match = (
        Entry.account_id,
        Entry.category_id,
        Entry.direction,
        Entry.date,
        Entry.amount,
        Entry.description,
    )
    known = {
        tuple(row)
        for row in db.execute(
            select(*match).where(
                Entry.organization_id == tenant,
                Entry.cancelled_at.is_(None),
                tuple_(*match).in_([match_key(entry) for entry in valid]),
            )
        )
    }
    appeared: set[tuple[object, ...]] = set()
    for candidate in rows:
        entry = candidate.entry
        if entry is None or candidate.errors:
            continue
        account = accounts.get(entry.account_id)
        category = categories.get(entry.category_id)
        if account is None or account.archived or account.currency != candidate.currency:
            candidate.errors.append("invalid_account")
        if category is None or category.archived or category.direction != entry.direction:
            candidate.errors.append("invalid_category")
        identity = match_key(entry)
        if identity in known or identity in appeared:
            candidate.errors.append("duplicate")
        appeared.add(identity)
    return rows


@router.get("/template")
def template(access: Read) -> Response:
    if access.role == "member":
        raise rejected(403, "forbidden")
    return Response(
        ",".join(IMPORT_FIELDS) + "\r\n",
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="finora-import-template.csv"'},
    )


@router.post("/preview", dependencies=writes)
def preview(data: Incoming, db: DB, access: Write) -> dict[str, object]:
    tenant = access.organization_id
    rows = validate_candidates(db, tenant, data)
    bad = sum(bool(row.errors) for row in rows)
    expiry = str(int(utcnow().timestamp()) + 900)
    signature = preview_signature(str(tenant), str(access.user_id), fingerprint(data), expiry)
    token = None if bad else f"{expiry}.{signature}"
    return {
        "valid": len(rows) - bad,
        "rejected": bad,
        "token": token,
        "rows": [
            {
                "line": row.line,
                "errors": row.errors,
                "currency": row.currency,
                "description": row.entry.description if row.entry else None,
                "date": row.entry.date if row.entry else None,
                "amount": str(row.entry.amount) if row.entry else None,
            }
            for row in rows
        ],
    }


@router.post("/confirm", dependencies=writes)
def confirm(data: Incoming, db: DB, access: Write) -> dict[str, object]:
    tenant = access.organization_id
    payload = fingerprint(data)
    previous = db.scalar(
        select(LedgerImport).where(
            LedgerImport.organization_id == tenant,
            LedgerImport.fingerprint == payload,
        )
    )
    if previous:
        return {"id": previous.id, "imported": previous.row_count, "rejected": 0, "replayed": True}
    validate_token(data.preview_token, str(tenant), str(access.user_id), payload)
    rows = validate_candidates(db, tenant, data)
    if any(row.errors for row in rows):
        raise rejected(409, "import_validation_changed")
    job = LedgerImport(
        organization_id=tenant, actor_id=access.user_id, fingerprint=payload, row_count=len(rows)
    )
    db.add(job)
    db.flush()
    entries = []
    for row in rows:
        assert row.entry is not None
        entries.append(
            Entry(
                organization_id=tenant,
                actor_id=access.user_id,
                currency=row.currency,
                **row.entry.model_dump(),
            )
        )
    db.add_all(entries)
    db.flush()
    for entry in entries:
        audit_event(db, tenant, access.user_id, "transaction_imported", entry.id)
    audit_event(db, tenant, access.user_id, "import_completed", job.id)
    for currency in sorted({row.currency for row in rows}):
        evaluate_alerts(db, tenant, access.user_id, currency)
    db.commit()
    return {"id": job.id, "imported": job.row_count, "rejected": 0, "replayed": False}
