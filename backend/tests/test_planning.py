from asyncio import gather
from datetime import date, timedelta
from decimal import Decimal

import pytest
from test_finance import key
from test_identity import anyio_backend as anyio_backend
from test_identity import client, create_user, email
from test_identity import database as database
from test_identity import use_database as use_database

from app.identity_models import utcnow
from app.planning_service import period_bounds


def test_period_boundaries() -> None:
    assert period_bounds(date(2028, 2, 1), None, "monthly")[1] == date(2028, 2, 29)
    assert period_bounds(date(2028, 4, 1), None, "quarterly")[1] == date(2028, 6, 30)
    assert period_bounds(date(2028, 1, 1), None, "annual")[1] == date(2028, 12, 31)


@pytest.mark.anyio
async def test_budget_and_alert_lifecycle() -> None:
    async with client() as owner, client() as guest:
        await create_user(owner, email())
        foreign_email = email()
        await create_user(guest, foreign_email)
        org = (await owner.post("organizations", json={"name": "Budget fixture"})).json()["id"]
        other_org = (
            await guest.post("organizations", json={"name": "Other budget fixture"})
        ).json()["id"]
        base = f"organizations/{org}/finance"
        foreign = f"organizations/{other_org}/finance"
        categories = (await owner.get(base + "/categories")).json()
        expense = next(row["id"] for row in categories if row["name"] == "Software")
        foreign_category = next(
            row["id"]
            for row in (await guest.get(foreign + "/categories")).json()
            if row["direction"] == "expense"
        )
        today = utcnow().date()
        first_day = today.replace(day=1).isoformat()
        payload = {
            "name": "Software limit",
            "category_id": expense,
            "amount": "100.00",
            "currency": "USD",
            "period": "monthly",
            "start_date": first_day,
        }
        response = await owner.post(base + "/budgets", headers=key(), json=payload)
        assert response.status_code == 201, response.text
        budget = response.json()
        assert budget["spent"] == "0.00"
        assert (await owner.post(base + "/budgets", headers=key(), json=payload)).status_code == 409
        assert (
            await owner.post(
                base + "/budgets",
                headers=key(),
                json={
                    **payload,
                    "category_id": foreign_category,
                },
            )
        ).status_code == 404
        assert (
            await owner.post(
                base + "/budgets",
                headers=key(),
                json={
                    **payload,
                    "currency": "BRL",
                    "start_date": (today.replace(day=1) + timedelta(days=1)).isoformat(),
                },
            )
        ).status_code == 422
        assert (
            await owner.post(
                base + "/budgets",
                headers=key(),
                json={
                    **payload,
                    "currency": "BRL",
                    "amount": "100.001",
                },
            )
        ).status_code == 422
        huge = await owner.post(
            base + "/budgets",
            headers=key(),
            json={
                **payload,
                "currency": "BRL",
                "amount": "9999999999999999.99",
            },
        )
        assert huge.status_code == 201 and huge.json()["amount"] == "9999999999999999.99"
        identifier = budget["id"]
        assert (
            await owner.put(
                base + f"/budgets/{identifier}",
                json={
                    **payload,
                    "name": "Software updated",
                },
            )
        ).status_code == 200
        account = {
            "name": "USD cash",
            "kind": "cash",
            "currency": "USD",
            "opening_balance": "500.00",
        }
        debit = await owner.post(base + "/accounts", headers=key(), json=account)
        credit = await owner.post(
            base + "/accounts", headers=key(), json={**account, "name": "Other USD"}
        )
        brl = await owner.post(
            base + "/accounts", headers=key(), json={**account, "name": "BRL", "currency": "BRL"}
        )
        transaction = {
            "description": "Budget fixture item",
            "direction": "expense",
            "amount": "80.00",
            "account_id": debit.json()["id"],
            "category_id": expense,
            "date": today.isoformat(),
        }
        posted = await owner.post(base + "/transactions", headers=key(), json=transaction)
        assert posted.status_code == 201
        assert (
            await owner.post(
                base + "/transactions",
                headers=key(),
                json={
                    **transaction,
                    "account_id": brl.json()["id"],
                    "amount": "7.00",
                },
            )
        ).status_code == 201
        assert (
            await owner.post(
                base + "/transfers",
                headers=key(),
                json={
                    "description": "Internal",
                    "source_id": debit.json()["id"],
                    "destination_id": credit.json()["id"],
                    "amount": "1.00",
                    "date": today.isoformat(),
                },
            )
        ).status_code == 201
        assert (await owner.get(base + "/budgets/summary")).json()["spent"] == "80.00"
        assert (await owner.get(base + "/budgets/summary?currency=BRL")).json()["spent"] == "7.00"
        created = await gather(*[owner.post(base + "/alerts/evaluate") for _ in range(2)])
        assert [item.json()["created"] for item in created] == [0, 0]
        near = (await owner.get(base + "/alerts?currency=USD")).json()
        assert len(near) == 1 and near[0]["kind"] == "budget_near"
        assert (await owner.post(base + f"/alerts/{near[0]['id']}/read")).status_code == 204
        assert (await owner.get(base + "/alerts?status=unread")).json() == []
        over = await owner.post(
            base + "/transactions", headers=key(), json={**transaction, "amount": "20.01"}
        )
        assert over.status_code == 201
        current = (await owner.get(base + f"/budgets/{identifier}")).json()
        assert current["state"] == "over" and current["excess"] == "0.01"
        assert current["evolution"][0]["spent"] == "100.01"
        assert (await owner.delete(base + f"/transactions/{over.json()['id']}")).status_code == 204
        assert (await owner.get(base + "/budgets/summary")).json()["spent"] == "80.00"
        assert (await guest.get(base + f"/budgets/{identifier}")).status_code == 404
        assert (await guest.delete(foreign + f"/budgets/{identifier}")).status_code == 404
        user = (await guest.get("auth/me")).json()["id"]
        assert (
            await owner.post(
                f"organizations/{org}/members", json={"user_id": user, "role": "member"}
            )
        ).status_code == 202
        assert (await guest.get(base + f"/budgets/{identifier}")).status_code == 200
        assert (await guest.delete(base + f"/budgets/{identifier}")).status_code == 403
        assert (await owner.delete(base + f"/budgets/{identifier}")).status_code == 204
        assert (await owner.get(base + "/budgets/summary")).json()["spent"] == "0.00"
        assert (await owner.get(base + f"/budgets/{identifier}")).json()["archived"] is True


@pytest.mark.anyio
async def test_goals_forecasts_calendar_and_scenario_keep_ledger_separate() -> None:
    async with client() as owner:
        await create_user(owner, email())
        org = (await owner.post("organizations", json={"name": "Planning fixture"})).json()["id"]
        base = f"organizations/{org}/finance"
        today = utcnow().date()
        tomorrow = (today + timedelta(days=1)).isoformat()
        account = await owner.post(
            base + "/accounts",
            headers=key(),
            json={
                "name": "Cash",
                "kind": "cash",
                "currency": "USD",
                "opening_balance": "100.00",
            },
        )
        income = next(
            row["id"]
            for row in (await owner.get(base + "/categories")).json()
            if row["direction"] == "income"
        )
        expense = next(
            row["id"]
            for row in (await owner.get(base + "/categories")).json()
            if row["direction"] == "expense"
        )
        ledger = {
            "account_id": account.json()["id"],
            "date": today.isoformat(),
            "direction": "income",
            "category_id": income,
            "description": "Once only",
            "amount": "30.00",
        }
        assert (
            await owner.post(base + "/transactions", headers=key(), json=ledger)
        ).status_code == 201
        recurrence = await owner.post(
            base + "/recurrences",
            headers=key(),
            json={
                "account_id": account.json()["id"],
                "category_id": expense,
                "direction": "expense",
                "description": "Scheduled cost",
                "amount": "10.00",
                "frequency": "weekly",
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=7)).isoformat(),
            },
        )
        assert recurrence.status_code == 201
        assert (await owner.post(base + "/recurrences/process")).json()["posted"] == 1
        assert (
            await owner.post(
                base + "/planned-movements",
                headers=key(),
                json={
                    "name": "Planned receipt",
                    "currency": "USD",
                    "amount": "5.00",
                    "event_date": tomorrow,
                    "direction": "income",
                },
            )
        ).status_code == 201
        low = {"kind": "low_balance", "currency": "USD", "threshold": "125.00", "active": True}
        rule = await owner.post(base + "/alert-rules", headers=key(), json=low)
        assert (
            rule.status_code == 201
            and (await owner.post(base + "/alerts/evaluate")).json()["created"] == 0
        )
        assert (
            await owner.put(
                base + f"/alert-rules/{rule.json()['id']}", json={**low, "active": False}
            )
        ).status_code == 200
        goal = await owner.post(
            base + "/goals",
            headers=key(),
            json={
                "name": "Reserve goal",
                "currency": "USD",
                "amount": "10.00",
                "priority": "high",
                "due_date": tomorrow,
            },
        )
        record = goal.json()["id"]
        assert (
            await owner.patch(base + f"/goals/{record}", json={"status": "paused"})
        ).status_code == 200
        contribution = {
            "amount": "10.00",
            "contribution_date": today.isoformat(),
            "note": "Intent only",
        }
        assert (
            await owner.post(
                base + f"/goals/{record}/contributions", headers=key(), json=contribution
            )
        ).status_code == 409
        await owner.patch(base + f"/goals/{record}", json={"status": "active"})
        request_key = key()
        first = await owner.post(
            base + f"/goals/{record}/contributions", headers=request_key, json=contribution
        )
        second = await owner.post(
            base + f"/goals/{record}/contributions", headers=request_key, json=contribution
        )
        assert first.status_code == 201 and first.json()["id"] == second.json()["id"]
        assert (await owner.get(base + f"/goals/{record}")).json()["status"] == "completed"
        alerts = (await owner.get(base + "/alerts")).json()
        assert {row["kind"] for row in alerts} == {"low_balance", "goal_due", "goal_complete"}
        planned = {
            "name": "Invest",
            "currency": "USD",
            "income_bps": 1000,
            "adjustments": [
                {
                    "label": "Equipment",
                    "amount": "20.00",
                    "kind": "investment",
                    "event_date": tomorrow,
                }
            ],
        }
        scenario = await owner.post(base + "/scenarios", headers=key(), json=planned)
        assert scenario.status_code == 201
        scenario_id = scenario.json()["id"]
        assert (
            await owner.put(
                base + f"/scenarios/{scenario_id}", json={**planned, "name": "Equipment"}
            )
        ).status_code == 200
        data = (await owner.get(base + f"/projections?scenario_id={scenario_id}")).json()
        assert data["opening"] == "120.00"
        assert data["history_income"] == "30.00" and data["history_expense"] == "0.00"
        assert data["points"][-1]["base"] == "145.00"
        assert data["points"][-1]["scenario"] == "128.00"
        assert Decimal(data["points"][0]["known"]) == Decimal("5")
        calendar = (await owner.get(base + f"/calendar?month={tomorrow[:7]}&source=planned")).json()
        assert calendar["items"][0]["label"] == "Planned receipt"
        assert (await owner.get(base + "/transactions")).json()["total"] == 2
        assert (await owner.get(base + "/dashboard")).json()["balance"] == "120.00"
        assert (await owner.delete(base + f"/scenarios/{scenario_id}")).status_code == 204
        assert (
            await owner.get(base + f"/projections?scenario_id={scenario_id}")
        ).status_code == 409
