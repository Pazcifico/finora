import re
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BeforeValidator, Field, StrictBool

from app.finance_schemas import Currency, Direction, FinancialDate, Input
from app.identity_schemas import Name


def planning_decimal(value: object) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,16}(\.[0-9]{1,2})?", value):
        raise ValueError("Expected a decimal string with at most two fractional digits")
    return Decimal(value).quantize(Decimal("0.01"))


Amount = Annotated[Decimal, BeforeValidator(planning_decimal), Field(gt=0)]
Threshold = Annotated[Decimal, BeforeValidator(planning_decimal)]
AlertKind = Literal[
    "budget_near", "budget_reached", "budget_over", "goal_due", "goal_complete", "low_balance"
]


class PlanInput(Input):
    name: Name
    description: str = Field(default="", max_length=500)
    currency: Currency


class BudgetInput(PlanInput):
    category_id: UUID
    amount: Amount
    period: Literal["monthly", "quarterly", "annual", "custom"]
    start_date: FinancialDate
    end_date: FinancialDate | None = None


class GoalInput(PlanInput):
    amount: Amount
    due_date: FinancialDate
    priority: Literal["low", "medium", "high"]


class GoalStatus(Input):
    status: Literal["active", "paused", "completed"]


class ContributionInput(Input):
    amount: Amount
    contribution_date: FinancialDate
    note: str = Field(default="", max_length=500)


class AlertRuleInput(Input):
    kind: AlertKind
    currency: Currency
    threshold: Threshold
    active: StrictBool


class AdjustmentInput(Input):
    label: Name
    amount: Amount
    kind: Literal["income", "expense", "investment"]
    event_date: FinancialDate


class ScenarioInput(PlanInput):
    income_bps: int = Field(default=0, ge=-10000, le=100000, strict=True)
    expense_bps: int = Field(default=0, ge=-10000, le=100000, strict=True)
    adjustments: list[AdjustmentInput] = Field(default_factory=list, max_length=100)


class MovementInput(PlanInput):
    amount: Amount
    direction: Direction
    event_date: FinancialDate
