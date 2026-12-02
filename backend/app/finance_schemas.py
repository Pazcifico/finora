import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.identity_schemas import Name


def decimal_string(value: object) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,12}(\.[0-9]{1,2})?", value):
        raise ValueError("Expected a decimal string with at most two fractional digits")
    return Decimal(value).quantize(Decimal("0.01"))


def date_string(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Expected an ISO financial date")
    return value


FinancialDate = Annotated[date, BeforeValidator(date_string)]
Money = Annotated[Decimal, BeforeValidator(decimal_string)]
Positive = Annotated[Decimal, BeforeValidator(decimal_string), Field(gt=0)]
Currency = Literal["USD", "BRL", "EUR"]
Direction = Literal["income", "expense"]
AccountKind = Literal["checking", "savings", "cash", "wallet", "other"]
Frequency = Literal["weekly", "monthly", "annual"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AccountEdit(Input):
    name: Name
    kind: AccountKind
    description: str = Field(default="", max_length=500)


class AccountInput(AccountEdit):
    currency: Currency
    opening_balance: Money


class CategoryEdit(Input):
    name: Name
    icon: Literal["tag", "briefcase", "wallet", "shopping", "home", "card"] = "tag"
    color: str = Field(default="#08775d", pattern=r"^#[0-9a-fA-F]{6}$")


class CategoryInput(CategoryEdit):
    direction: Direction


class CashInput(Input):
    amount: Positive
    description: Name


class EntryInput(CashInput):
    account_id: UUID
    category_id: UUID
    direction: Direction
    date: FinancialDate
    notes: str = Field(default="", max_length=500)


class TransferInput(CashInput):
    source_id: UUID
    destination_id: UUID
    date: FinancialDate


class RuleInput(CashInput):
    account_id: UUID
    category_id: UUID
    direction: Direction
    frequency: Frequency
    start_date: FinancialDate
    end_date: FinancialDate | None = None


class RuleStatus(Input):
    active: bool


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AccountView(View):
    id: UUID
    name: str
    kind: str
    description: str
    currency: str
    opening_balance: Decimal
    archived: bool


class CategoryView(View):
    id: UUID
    name: str
    direction: str
    icon: str
    color: str
    archived: bool


class MovementView(View):
    id: UUID
    amount: Decimal
    currency: str
    description: str
    actor_id: UUID
    created_at: datetime


class EntryView(MovementView):
    account_id: UUID
    category_id: UUID
    direction: str
    date: date
    notes: str
    updated_at: datetime
    cancelled_at: datetime | None


class TransferView(MovementView):
    source_id: UUID
    destination_id: UUID
    date: date
    cancelled_at: datetime | None


class RuleView(MovementView):
    account_id: UUID
    category_id: UUID
    direction: str
    frequency: str
    start_date: date
    next_date: date
    end_date: date | None
    active: bool
