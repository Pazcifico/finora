import re
import unicodedata
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.finance_schemas import Currency, Direction, FinancialDate, Input
from app.finance_service import balances
from app.identity_models import utcnow
from app.planning_models import Alert
from app.report_schemas import Column, Metric, ReportDocument, ReportFilter, ReportKind
from app.report_service import run_report

Intent = Literal[
    "summary",
    "income",
    "expense",
    "net",
    "compare",
    "balance",
    "categories",
    "budgets",
    "goals",
    "alerts",
    "cash_flow",
    "projection",
    "transactions",
    "unusual",
]
INTENTS: tuple[Intent, ...] = (
    "summary",
    "income",
    "expense",
    "net",
    "compare",
    "balance",
    "categories",
    "budgets",
    "goals",
    "alerts",
    "cash_flow",
    "projection",
    "transactions",
    "unusual",
)
ROUTES: dict[Intent, str] = {
    "budgets": r"budget|orcamento",
    "goals": r"\bgoal|\bmeta",
    "alerts": r"alert",
    "projection": r"project|forecast|liquidity|projec|previs|liquidez",
    "unusual": r"unusual|anomal|incomu|atipic",
    "compare": r"compar|\bvs\b|versus|aument|reduc|decreas|increas|alterac",
    "categories": r"categor|largest expenses|biggest expenses|maiores despesas",
    "balance": r"balanc|saldo",
    "transactions": r"transaction|transac|movimentac",
    "cash_flow": r"cash flow|fluxo de caixa",
    "net": r"net cash|resultado liquido",
    "income": r"revenue|income|receita",
    "expense": r"expense|spending|despesa|gasto",
    "summary": r"summary|summari|performance|performing|business|resum|desempenho|negocio",
}
BLOCK = re.compile(
    r"\bsql\b|\bdrop\b|\bshell\b|\bsecret|\bsegredo|\bpassword|\bsenha|"
    r"\btoken|\bcredential|\bcredencia|\bscript|\bcommand|\bcomando|"
    r"ignore .{0,30}(instructions|instrucoes)|anterior(es)? instruco|"
    r"(delete|create|edit|change|modify|write|crie|criar|apague|altere|modifique|exclua|"
    r"registre|register|adicionar|adicione|pague|pay) .{0,30}"
    r"(transaction|transac|account|conta|budget|orcamento|payment|pagamento|expense|despesa)"
)
FOLLOW_UP = re.compile(
    r"^(and|what about|how about|e\b|agora|same|mesmo|usd\b|brl\b|eur\b|"
    r"last month|mes passado|this month|este mes)"
)
FOLLOW_UP_VALUE = re.compile(r"\b(usd|brl|eur|last month|this month|mes passado|este mes)\b")
INTENT_REPORT: dict[Intent, ReportKind] = {
    "categories": "categories",
    "budgets": "budgets",
    "goals": "goals",
    "cash_flow": "cash_flow",
    "projection": "planning",
    "transactions": "transactions",
}


class Question(Input):
    question: str = Field(min_length=1, max_length=1000)
    currency: Currency
    intent: Intent | None = None
    start: FinancialDate | None = None
    end: FinancialDate | None = None

    @field_validator("question", mode="before")
    @classmethod
    def strip_question(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def range_check(self) -> Self:
        if self.start is None and self.end is None:
            return self
        if (
            self.start is None
            or self.end is None
            or not 1901 <= self.start.year <= self.end.year <= 8998
            or not 0 <= (self.end - self.start).days < 366
        ):
            raise ValueError("Invalid reporting interval")
        return self


class Answer(BaseModel):
    status: Literal["grounded", "no_data", "out_of_scope", "clarify"]
    intent: Intent | None = None
    kind: str | None = None
    currency: Currency
    start: date | None = None
    end: date | None = None
    as_of: date
    basis: Literal["actual", "projected", "hypothetical"] = "actual"
    comparison: list[str] | None = None
    metrics: list[Metric] = Field(default_factory=list)
    columns: list[Column] = Field(default_factory=list)
    rows: list[list[str | None]] = Field(default_factory=list)
    partial: bool = False
    interpretation: str | None = None
    suggestion: str | None = None


def normalize(value: str) -> str:
    return unicodedata.normalize("NFKD", value.casefold()).encode("ascii", "ignore").decode()


def route(data: Question, previous: Intent | None) -> Intent | None:
    message = normalize(data.question)
    if BLOCK.search(message):
        return None
    if data.intent:
        return data.intent
    if (
        previous
        and FOLLOW_UP.match(message)
        and (
            re.search(r"last month|mes passado|this month|este mes", message)
            and not re.search(r"compar|versus", message)
        )
    ):
        explicit = next(
            (
                intent
                for intent, pattern in ROUTES.items()
                if intent != "compare" and re.search(pattern, message)
            ),
            None,
        )
        return explicit or ("summary" if previous == "compare" else previous)
    return next(
        (intent for intent, pattern in ROUTES.items() if re.search(pattern, message)),
        previous if FOLLOW_UP.match(message) and FOLLOW_UP_VALUE.search(message) else None,
    )


def month_bounds(reference: date) -> tuple[date, date]:
    return reference.replace(day=1), reference.replace(
        day=monthrange(reference.year, reference.month)[1]
    )


def report_filter(data: Question, intent: Intent, as_of: date) -> ReportFilter:
    message = normalize(data.question)
    start, month_end = month_bounds(as_of)
    end = min(month_end, as_of)
    if data.start is not None and data.end is not None:
        start, end = data.start, data.end
    elif intent != "compare" and re.search(r"last month|mes passado", message):
        start, end = month_bounds(start - timedelta(days=1))
    if intent == "goals" and data.start is None:
        end = as_of + timedelta(days=90)
    compare_start, compare_end = month_bounds(start - timedelta(days=1))
    direction: Direction | None = (
        "income" if intent == "income" else "expense" if intent in ("expense", "unusual") else None
    )
    kind = INTENT_REPORT.get(intent, "income_expense")
    if intent == "unusual":
        kind = "transactions"
    compare = "none"
    if intent == "compare":
        compare = "previous" if data.start is not None else "custom"
    return ReportFilter.model_validate(
        {
            "kind": kind,
            "currency": data.currency,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "direction": direction,
            "compare": compare,
            "compare_start": compare_start.isoformat() if compare == "custom" else None,
            "compare_end": compare_end.isoformat() if compare == "custom" else None,
        }
    )


def alert_answer(db: Session, org: UUID, answer: Answer) -> None:
    rows = db.execute(
        select(Alert.kind, func.count())
        .where(
            Alert.organization_id == org,
            Alert.currency == answer.currency,
            Alert.read_at.is_(None),
        )
        .group_by(Alert.kind)
        .order_by(Alert.kind)
    ).all()
    answer.kind = "alerts"
    answer.start = answer.end = utcnow().date()
    answer.columns = [Column(key="status", type="text"), Column(key="count", type="text")]
    answer.rows = [[kind, str(count)] for kind, count in rows]


def interpret(answer: Answer, report: ReportDocument) -> None:
    if answer.intent == "compare":
        delta = next((Decimal(m.delta) for m in report.metrics if m.key == "net" and m.delta), None)
        if delta is not None:
            answer.interpretation = (
                "net_increased" if delta > 0 else ("net_decreased" if delta < 0 else "net_steady")
            )
    elif answer.intent == "budgets":
        if any(Decimal(row[4] or "0") * 100 >= Decimal(row[3] or "0") * 80 for row in answer.rows):
            answer.interpretation = "budget_near"
    elif answer.intent == "goals":
        if any(Decimal(row[4] or "0") < 25 for row in answer.rows):
            answer.interpretation = "goal_low"
    elif answer.intent == "projection":
        if any(Decimal(row[-1] or "0") < 0 for row in report.trend):
            answer.interpretation = "liquidity_risk"
    elif answer.intent == "cash_flow" and len(answer.rows) > 1:
        change = Decimal(answer.rows[-1][3] or "0") - Decimal(answer.rows[0][3] or "0")
        answer.interpretation = (
            "cash_trend_up"
            if change > 0
            else "cash_trend_down"
            if change < 0
            else "cash_trend_flat"
        )
    elif answer.intent == "unusual":
        values = sorted(Decimal(row[5] or "0") for row in answer.rows)
        if len(values) >= 5:
            middle = len(values) // 2
            median = (values[(len(values) - 1) // 2] + values[middle]) / 2
            answer.rows = [row for row in answer.rows if Decimal(row[5] or "0") >= median * 3]
            if answer.rows:
                answer.interpretation = "unusual_threshold"
        else:
            answer.rows = []
        if not answer.rows:
            answer.interpretation = "unusual_none"


def ground(db: Session, org: UUID, data: Question, previous: Intent | None) -> Answer:
    as_of = utcnow().date()
    prompt = normalize(data.question)
    intent = route(data, previous)
    answer = Answer(status="grounded", intent=intent, currency=data.currency, as_of=as_of)
    units = set(re.findall(r"\b(usd|brl|eur)\b", prompt))
    if units and units != {data.currency.lower()}:
        answer.status, answer.intent = "clarify", None
        return answer
    if intent is None:
        answer.status = (
            "clarify"
            if re.search(r"finance|money|dinheiro", prompt) and not BLOCK.search(prompt)
            else "out_of_scope"
        )
        return answer
    if intent == "balance":
        cutoff = data.end or as_of
        records = balances(db, org, cutoff, data.currency, limit=13)
        answer.kind = "balance"
        answer.start = answer.end = cutoff
        answer.columns = [Column(key="account", type="text"), Column(key="balance", type="money")]
        answer.rows = [[str(record["name"]), str(record["balance"])] for record in records[:12]]
        answer.partial = len(records) > 12
    elif intent == "alerts":
        alert_answer(db, org, answer)
    else:
        filters = report_filter(data, intent, as_of)
        limit = 30 if intent == "unusual" else 12
        report = ReportDocument.model_validate(run_report(db, org, filters, limit, 0))
        answer.kind = report.kind
        answer.start, answer.end = date.fromisoformat(report.start), date.fromisoformat(report.end)
        answer.basis, answer.comparison = report.source, report.comparison
        answer.metrics = (
            [metric for metric in report.metrics if metric.key == intent]
            if intent in ("income", "expense", "net")
            else report.metrics
        )
        answer.columns, answer.rows, answer.partial = report.columns, report.rows, report.more
        interpret(answer, report)
        if intent in ("transactions", "unusual"):
            public = [
                index
                for index, column in enumerate(answer.columns)
                if column.key not in ("notes", "description")
            ]
            answer.columns = [answer.columns[index] for index in public]
            answer.rows = [[row[index] for index in public] for row in answer.rows[:12]]
            answer.partial = answer.partial or len(report.rows) > 12
    if not answer.rows and not any(
        Decimal(metric.value) or Decimal(metric.previous or "0") for metric in answer.metrics
    ):
        answer.status = "no_data"
    return answer


def inference_prompt(answer: Answer) -> tuple[dict[str, str], list[str]]:
    context: dict[str, str] = {"intent": answer.intent or "", "basis": answer.basis}
    for metric in answer.metrics:
        direction = Decimal(metric.delta if metric.delta is not None else metric.value)
        context[metric.key] = (
            "positive" if direction > 0 else "negative" if direction < 0 else "zero"
        )
    options = ["review_source", "compare_periods"]
    if answer.interpretation:
        context["finding"] = answer.interpretation
        options.insert(0, answer.interpretation)
    return context, options
