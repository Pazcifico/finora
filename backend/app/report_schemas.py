from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.finance_schemas import Currency, Direction, FinancialDate, Input
from app.identity_schemas import Name

ReportKind = Literal[
    "income_expense",
    "cash_flow",
    "accounts",
    "categories",
    "transactions",
    "transfers",
    "budgets",
    "goals",
    "planning",
]
DocumentFormat = Literal["pdf", "xlsx", "csv"]

IMPORT_FIELDS = (
    "date",
    "description",
    "amount",
    "currency",
    "direction",
    "account_id",
    "category_id",
    "notes",
)
IMPORT_REQUIRED = IMPORT_FIELDS[:-1]
IMPORT_MAX_ROWS = 500
IMPORT_MAX_BYTES = 512 * 1024


class ReportFilter(Input):
    kind: ReportKind
    currency: Currency
    start: FinancialDate
    end: FinancialDate
    account_id: UUID | None = None
    category_id: UUID | None = None
    direction: Direction | None = None
    status: Literal["posted", "cancelled", "all"] = "posted"
    compare: Literal["none", "previous", "year", "custom"] = "none"
    compare_start: FinancialDate | None = None
    compare_end: FinancialDate | None = None
    horizon: Literal[30, 60, 90] = 30
    scenario_id: UUID | None = None

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if not 1901 <= self.start.year <= self.end.year <= 8998:
            raise ValueError("Unsupported report year")
        if not 0 <= (self.end - self.start).days < 366:
            raise ValueError("Reports cover at most 366 calendar days")
        if self.compare == "custom":
            if self.compare_start is None or self.compare_end is None:
                raise ValueError("Custom comparison requires a range")
            if not 1900 <= self.compare_start.year <= self.compare_end.year <= 8999:
                raise ValueError("Unsupported comparison year")
            if not 0 <= (self.compare_end - self.compare_start).days < 366:
                raise ValueError("Comparison covers at most 366 calendar days")
        elif self.compare_start is not None or self.compare_end is not None:
            raise ValueError("Comparison dates require a custom range")
        if self.kind == "planning":
            if self.compare != "none" or self.account_id or self.category_id or self.direction:
                raise ValueError("Planning uses its own horizon and scenario")
        elif self.scenario_id is not None:
            raise ValueError("Scenarios apply to planning reports")
        if self.kind in ("transfers", "goals") and (self.category_id or self.direction):
            raise ValueError("Category and direction do not apply to these reports")
        if self.kind in ("budgets", "goals") and self.account_id is not None:
            raise ValueError("These reports are organization-wide")
        return self


class SavedReportInput(Input):
    name: Name
    filters: ReportFilter


class ExportInput(Input):
    filters: ReportFilter
    format: DocumentFormat
    locale: Literal["en-US", "pt-BR"] = "en-US"
    revision: str | None = Field(default=None, max_length=60)


class Metric(BaseModel):
    key: str
    value: str
    previous: str | None
    delta: str | None
    percent: str | None


class Column(BaseModel):
    key: str
    type: Literal["text", "date", "money", "percent"]


class ReportDocument(BaseModel):
    kind: ReportKind
    currency: Currency
    start: str
    end: str
    source: Literal["actual", "projected", "hypothetical"]
    comparison: list[str] | None
    metrics: list[Metric]
    columns: list[Column]
    rows: list[list[str | None]]
    more: bool
    trend: list[list[str | None]]
    revision: str = ""


class CsvInput(Input):
    content: str
    mapping: dict[str, str] = Field(max_length=len(IMPORT_FIELDS))
    delimiter: Literal[",", ";"] = ","
    preview_token: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_mapping(self) -> Self:
        if not set(IMPORT_REQUIRED) <= self.mapping.keys() <= set(IMPORT_FIELDS):
            raise ValueError("Missing or unknown CSV field")
        if len(set(self.mapping.values())) != len(self.mapping) or any(
            not name or len(name) > 100 for name in self.mapping.values()
        ):
            raise ValueError("Invalid column mapping")
        return self
