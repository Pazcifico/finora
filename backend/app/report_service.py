from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from typing import cast
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select, union_all
from sqlalchemy.orm import InstrumentedAttribute, Session
from sqlalchemy.sql.elements import ColumnElement

from app.finance_models import Account, Category, Entry, Transfer
from app.finance_service import owned
from app.identity_models import utcnow
from app.identity_security import rejected
from app.planning_models import Budget, Contribution, Goal, Scenario
from app.planning_service import ZERO, projection
from app.report_schemas import ReportFilter

CENT = Decimal("0.01")
Cell = str | None
Table = list[list[Cell]]


@dataclass
class Dataset:
    columns: list[tuple[str, str]]
    rows: Table
    totals: dict[str, Decimal]
    more: bool = False


def operating_scope(
    org: UUID, f: ReportFilter, start: date, end: date
) -> list[ColumnElement[bool]]:
    clauses = [
        Entry.organization_id == org,
        Entry.currency == f.currency,
        Entry.date.between(start, end),
    ]
    if f.account_id:
        clauses.append(Entry.account_id == f.account_id)
    if f.category_id:
        clauses.append(Entry.category_id == f.category_id)
    if f.direction:
        clauses.append(Entry.direction == f.direction)
    return clauses


def operating_totals(db: Session, scope: list[ColumnElement[bool]]) -> dict[str, Decimal]:
    income, expense = db.execute(
        select(
            func.coalesce(
                func.sum(case((Entry.direction == "income", Entry.amount), else_=ZERO)), ZERO
            ),
            func.coalesce(
                func.sum(case((Entry.direction == "expense", Entry.amount), else_=ZERO)), ZERO
            ),
        ).where(*scope, Entry.cancelled_at.is_(None))
    ).one()
    return {"income": income, "expense": expense, "net": income - expense}


def comparison_range(f: ReportFilter) -> tuple[date, date] | None:
    match f.compare:
        case "previous":
            return f.start - timedelta(days=(f.end - f.start).days + 1), f.start - timedelta(days=1)
        case "year":

            def anniversary(day: date) -> date:
                return day.replace(
                    year=day.year - 1, day=min(day.day, monthrange(day.year - 1, day.month)[1])
                )

            return anniversary(f.start), anniversary(f.end)
        case "custom":
            assert f.compare_start is not None and f.compare_end is not None
            return f.compare_start, f.compare_end
        case _:
            return None


def compare_totals(
    values: dict[str, Decimal], previous: dict[str, Decimal]
) -> list[dict[str, str | None]]:
    result = []
    for key, current in values.items():
        baseline = previous.get(key)
        delta = current - baseline if baseline is not None else None
        percent = (
            (delta * 100 / abs(baseline)).quantize(CENT, rounding=ROUND_HALF_EVEN)
            if delta is not None and baseline
            else None
        )
        result.append(
            {
                "key": key,
                "value": str(current),
                "previous": str(baseline) if baseline is not None else None,
                "delta": str(delta) if delta is not None else None,
                "percent": str(percent) if percent is not None else None,
            }
        )
    return result


def status_clause(
    column: InstrumentedAttribute[datetime | None], value: str
) -> ColumnElement[bool]:
    if value == "posted":
        return column.is_(None)
    if value == "cancelled":
        return column.is_not(None)
    return column.is_(None) | column.is_not(None)


def ledger_report(
    db: Session, org: UUID, f: ReportFilter, start: date, end: date, limit: int, offset: int
) -> Dataset:
    scope = operating_scope(org, f, start, end)
    totals = operating_totals(db, scope)
    if not limit:
        return Dataset([], [], totals)
    if f.kind == "transactions":
        records = list(
            db.execute(
                select(Entry, Account.name, Category.name)
                .join(Account, Account.id == Entry.account_id)
                .join(Category, Category.id == Entry.category_id)
                .where(*scope, status_clause(Entry.cancelled_at, f.status))
                .order_by(Entry.date, Entry.id)
                .limit(limit + 1)
                .offset(offset)
            )
        )
        return Dataset(
            [
                ("date", "date"),
                ("description", "text"),
                ("account", "text"),
                ("category", "text"),
                ("direction", "text"),
                ("amount", "money"),
                ("status", "text"),
                ("notes", "text"),
            ],
            [
                [
                    entry.date.isoformat(),
                    entry.description,
                    account,
                    category,
                    entry.direction,
                    str(entry.amount),
                    "cancelled" if entry.cancelled_at else "posted",
                    entry.notes,
                ]
                for entry, account, category in records[:limit]
            ],
            totals,
            len(records) > limit,
        )
    if f.kind == "categories":
        scope.append(Entry.direction == "expense")
        expense = operating_totals(db, scope)["expense"]
        records = list(
            db.execute(
                select(Category.name, func.sum(Entry.amount))
                .join(Category, Category.id == Entry.category_id)
                .where(*scope, Entry.cancelled_at.is_(None))
                .group_by(Category.id, Category.name)
                .order_by(func.sum(Entry.amount).desc(), Category.id)
                .limit(limit + 1)
                .offset(offset)
            )
        )
        return Dataset(
            [("category", "text"), ("expense", "money"), ("share", "percent")],
            [
                [
                    name,
                    str(amount),
                    str((amount * 100 / expense).quantize(CENT, rounding=ROUND_HALF_EVEN)),
                ]
                for name, amount in records[:limit]
            ],
            {"expense": expense},
            len(records) > limit,
        )
    start_month = func.date_trunc("month", Entry.date)
    income_sum = func.sum(case((Entry.direction == "income", Entry.amount), else_=ZERO))
    expense_sum = func.sum(case((Entry.direction == "expense", Entry.amount), else_=ZERO))
    months = list(
        db.execute(
            select(start_month, income_sum, expense_sum)
            .where(*scope, Entry.cancelled_at.is_(None))
            .group_by(start_month)
            .order_by(start_month)
            .limit(limit + 1)
            .offset(offset)
        )
    )
    return Dataset(
        [("month", "date"), ("income", "money"), ("expense", "money"), ("net", "money")],
        [[month.date().isoformat(), str(i), str(e), str(i - e)] for month, i, e in months[:limit]],
        totals,
        len(months) > limit,
    )


def transfer_scope(org: UUID, f: ReportFilter, start: date, end: date) -> list[ColumnElement[bool]]:
    clauses = [
        Transfer.organization_id == org,
        Transfer.currency == f.currency,
        Transfer.date.between(start, end),
    ]
    if f.account_id:
        clauses.append(
            or_(Transfer.source_id == f.account_id, Transfer.destination_id == f.account_id)
        )
    return clauses


def transfer_report(
    db: Session, org: UUID, f: ReportFilter, start: date, end: date, limit: int, offset: int
) -> Dataset:
    scope = transfer_scope(org, f, start, end)
    total = db.scalar(
        select(func.coalesce(func.sum(Transfer.amount), ZERO)).where(
            *scope, Transfer.cancelled_at.is_(None)
        )
    )
    rows: Table = []
    more = False
    if limit:
        source = Account.__table__.alias("source")
        destination = Account.__table__.alias("destination")
        result = list(
            db.execute(
                select(Transfer, source.c.name, destination.c.name)
                .join(source, Transfer.source_id == source.c.id)
                .join(destination, Transfer.destination_id == destination.c.id)
                .where(*scope, status_clause(Transfer.cancelled_at, f.status))
                .order_by(Transfer.date, Transfer.id)
                .limit(limit + 1)
                .offset(offset)
            )
        )
        rows = [
            [
                row.date.isoformat(),
                row.description,
                src,
                dst,
                str(row.amount),
                "cancelled" if row.cancelled_at else "posted",
            ]
            for row, src, dst in result[:limit]
        ]
        more = len(result) > limit
    return Dataset(
        [
            ("date", "date"),
            ("description", "text"),
            ("source", "text"),
            ("destination", "text"),
            ("amount", "money"),
            ("status", "text"),
        ],
        rows,
        {"moved": total or ZERO},
        more,
    )


def accounts_report(
    db: Session, org: UUID, f: ReportFilter, start: date, end: date, limit: int, offset: int
) -> Dataset:
    scope = operating_scope(org, f, start, end)
    totals = operating_totals(db, scope)
    parts = [
        select(
            Entry.account_id.label("id"),
            case((Entry.direction == "income", Entry.amount), else_=ZERO).label("income"),
            case((Entry.direction == "expense", Entry.amount), else_=ZERO).label("expense"),
            case((Entry.direction == "income", ZERO), else_=ZERO).label("inbound"),
            case((Entry.direction == "income", ZERO), else_=ZERO).label("outbound"),
        ).where(*scope, Entry.cancelled_at.is_(None))
    ]
    if f.category_id is None and f.direction is None:
        transfers = (*transfer_scope(org, f, start, end), Transfer.cancelled_at.is_(None))
        zero = case((Transfer.amount > ZERO, ZERO), else_=ZERO)
        parts.extend(
            [
                select(Transfer.destination_id, zero, zero, Transfer.amount, zero).where(
                    *transfers
                ),
                select(Transfer.source_id, zero, zero, zero, Transfer.amount).where(*transfers),
            ]
        )
    union = union_all(*parts).subquery()
    query = (
        select(
            Account.name,
            *(func.sum(union.c[key]) for key in ("income", "expense", "inbound", "outbound")),
        )
        .join(union, union.c.id == Account.id)
        .where(Account.organization_id == org)
    )
    if f.account_id:
        query = query.where(Account.id == f.account_id)
    rows = (
        list(
            db.execute(
                query.group_by(Account.id, Account.name)
                .order_by(Account.name, Account.id)
                .limit(limit + 1)
                .offset(offset)
            )
        )
        if limit
        else []
    )
    return Dataset(
        [
            ("account", "text"),
            ("income", "money"),
            ("expense", "money"),
            ("inbound", "money"),
            ("outbound", "money"),
            ("change", "money"),
        ],
        [
            [name, str(i), str(e), str(inc), str(out), str(i - e + inc - out)]
            for name, i, e, inc, out in rows[:limit]
        ],
        totals,
        len(rows) > limit,
    )


def budgets_report(
    db: Session, org: UUID, f: ReportFilter, start: date, end: date, limit: int, offset: int
) -> Dataset:
    query = (
        select(
            Budget.id,
            Budget.name,
            Budget.amount,
            Budget.start_date,
            Budget.end_date,
            func.coalesce(func.sum(Entry.amount), ZERO).label("spent"),
        )
        .outerjoin(
            Entry,
            and_(
                Entry.organization_id == org,
                Entry.category_id == Budget.category_id,
                Entry.currency == f.currency,
                Entry.direction == "expense",
                Entry.cancelled_at.is_(None),
                Entry.date.between(
                    func.greatest(Budget.start_date, start), func.least(Budget.end_date, end)
                ),
            ),
        )
        .where(
            Budget.organization_id == org,
            Budget.currency == f.currency,
            Budget.archived.is_(False),
            Budget.start_date <= end,
            Budget.end_date >= start,
        )
        .group_by(Budget.id)
    )
    if f.category_id:
        query = query.where(Budget.category_id == f.category_id)
    grouped = query.subquery()
    planned, spent = db.execute(
        select(
            func.coalesce(func.sum(grouped.c.amount), ZERO),
            func.coalesce(func.sum(grouped.c.spent), ZERO),
        )
    ).one()
    records = (
        list(
            db.execute(query.order_by(Budget.start_date, Budget.id).limit(limit + 1).offset(offset))
        )
        if limit
        else []
    )
    return Dataset(
        [
            ("name", "text"),
            ("start", "date"),
            ("end", "date"),
            ("planned", "money"),
            ("spent", "money"),
            ("remaining", "money"),
            ("excess", "money"),
        ],
        [
            [
                name,
                begin.isoformat(),
                finish.isoformat(),
                str(amount),
                str(used),
                str(max(amount - used, ZERO)),
                str(max(used - amount, ZERO)),
            ]
            for _, name, amount, begin, finish, used in records[:limit]
        ],
        {"planned": planned, "spent": spent},
        len(records) > limit,
    )


def goals_report(
    db: Session, org: UUID, f: ReportFilter, start: date, end: date, limit: int, offset: int
) -> Dataset:
    query = (
        select(
            Goal.id,
            Goal.name,
            Goal.amount,
            Goal.due_date,
            Goal.status,
            func.coalesce(func.sum(Contribution.amount), ZERO).label("saved"),
        )
        .outerjoin(
            Contribution,
            and_(
                Contribution.organization_id == org,
                Contribution.goal_id == Goal.id,
                Contribution.contribution_date <= end,
            ),
        )
        .where(
            Goal.organization_id == org,
            Goal.currency == f.currency,
            Goal.archived.is_(False),
            Goal.due_date.between(start, end),
        )
        .group_by(Goal.id)
    )
    grouped = query.subquery()
    amount, saved = db.execute(
        select(
            func.coalesce(func.sum(grouped.c.amount), ZERO),
            func.coalesce(func.sum(grouped.c.saved), ZERO),
        )
    ).one()
    records = (
        list(db.execute(query.order_by(Goal.due_date, Goal.id).limit(limit + 1).offset(offset)))
        if limit
        else []
    )
    return Dataset(
        [
            ("name", "text"),
            ("due", "date"),
            ("target", "money"),
            ("saved", "money"),
            ("progress", "percent"),
            ("status", "text"),
        ],
        [
            [
                name,
                due.isoformat(),
                str(target),
                str(actual),
                str((actual * 100 / target).quantize(CENT, rounding=ROUND_HALF_EVEN)),
                status,
            ]
            for _, name, target, due, status, actual in records[:limit]
        ],
        {"target": amount, "saved": saved},
        len(records) > limit,
    )


def run_report(
    db: Session, org: UUID, f: ReportFilter, limit: int, offset: int
) -> dict[str, object]:
    if f.account_id:
        if owned(db, Account, org, f.account_id).currency != f.currency:
            raise rejected(422, "report_account_currency_mismatch")
    if f.category_id:
        owned(db, Category, org, f.category_id)
    previous = comparison_range(f)
    start, end = f.start, f.end
    source = "actual"
    comparison: dict[str, Decimal] = {}
    trend: Table = []
    if f.kind == "planning":
        as_of = utcnow().date()
        start, end = as_of + timedelta(days=1), as_of + timedelta(days=f.horizon)
        scenario = owned(db, Scenario, org, f.scenario_id) if f.scenario_id else None
        if scenario and (scenario.archived or scenario.currency != f.currency):
            raise rejected(409, "scenario_unavailable")
        source = "hypothetical" if scenario else "projected"
        result = projection(db, org, f.currency, as_of, f.horizon, scenario)
        points = cast(list[dict[str, str | date | None]], result["points"])
        closing = points[-1]
        metrics = {"opening": Decimal(str(result["opening"]))}
        keys = ["known", "estimate", "base"] + (["scenario"] if scenario else [])
        for key in keys:
            metrics[key] = Decimal(str(closing[key]))
        values: Table = [
            [str(point["date"]), *(str(point[key]) for key in keys)] for point in points
        ]
        trend = values
        data = Dataset(
            [("date", "date"), *((key, "money") for key in keys)],
            values[offset : offset + limit],
            metrics,
            len(values) > offset + limit,
        )
    else:
        handler = {
            "transfers": transfer_report,
            "accounts": accounts_report,
            "budgets": budgets_report,
            "goals": goals_report,
        }.get(f.kind, ledger_report)
        if f.kind == "categories":
            f = f.model_copy(update={"direction": "expense"})
        data = handler(db, org, f, start, end, limit, offset)
        if previous:
            comparison = handler(db, org, f, *previous, 0, 0).totals
        if f.kind in ("income_expense", "cash_flow", "accounts", "transactions", "categories"):
            trend = ledger_report(
                db, org, f.model_copy(update={"kind": "cash_flow"}), start, end, 14, 0
            ).rows
    return {
        "kind": f.kind,
        "currency": f.currency,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "source": source,
        "comparison": [str(day) for day in previous] if previous else None,
        "metrics": compare_totals(data.totals, comparison),
        "columns": [{"key": key, "type": kind} for key, kind in data.columns],
        "rows": data.rows,
        "more": data.more,
        "trend": trend,
    }
