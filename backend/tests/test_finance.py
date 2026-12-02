from asyncio import gather
from datetime import date
from uuid import uuid4

import pytest
from test_identity import anyio_backend as anyio_backend
from test_identity import client, create_user, email
from test_identity import database as database
from test_identity import use_database as use_database

from app.finance_service import next_occurrence
from app.identity_models import utcnow


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid4())}


def test_month_and_leap_year_anchors() -> None:
    assert next_occurrence(date(2026, 2, 28), date(2026, 1, 31), "monthly") == date(2026, 3, 31)
    assert next_occurrence(date(2027, 2, 28), date(2024, 2, 29), "annual") == date(2028, 2, 29)


@pytest.mark.anyio
async def test_financial_lifecycle_and_concurrency() -> None:
    async with client() as owner, client() as other:
        await create_user(owner, email())
        outsider_email = email()
        await create_user(other, outsider_email)
        org = (await owner.post("organizations", json={"name": "Finance fixture"})).json()["id"]
        foreign_org = (await other.post("organizations", json={"name": "Separate fixture"})).json()[
            "id"
        ]
        base = f"organizations/{org}/finance"
        foreign = f"organizations/{foreign_org}/finance"
        payload = {
            "name": "Operating",
            "kind": "checking",
            "currency": "USD",
            "opening_balance": "100000000000.01",
        }
        first = await owner.post(base + "/accounts", json=payload, headers=key())
        assert first.status_code == 201, first.text
        source = first.json()["id"]
        assert (
            await owner.put(
                base + f"/accounts/{source}",
                json={
                    "name": "Operating renamed",
                    "kind": "checking",
                },
            )
        ).status_code == 200
        second = await owner.post(
            base + "/accounts",
            json={
                **payload,
                "name": "Reserve",
                "opening_balance": "0.00",
            },
            headers=key(),
        )
        destination = second.json()["id"]
        brl = (
            await owner.post(
                base + "/accounts",
                json={
                    **payload,
                    "name": "BRL",
                    "currency": "BRL",
                    "opening_balance": "0.50",
                },
                headers=key(),
            )
        ).json()["id"]
        foreign_id = (await other.post(foreign + "/accounts", json=payload, headers=key())).json()[
            "id"
        ]
        defaults = (await owner.get(base + "/categories")).json()
        assert len(defaults) == 6
        custom = (
            await owner.post(
                base + "/categories",
                headers=key(),
                json={
                    "name": "Special receipts",
                    "direction": "income",
                    "icon": "wallet",
                    "color": "#115599",
                },
            )
        ).json()["id"]
        assert (
            await owner.put(
                base + f"/categories/{custom}",
                json={
                    "name": "Receipts",
                    "icon": "tag",
                },
            )
        ).status_code == 200
        expense = next(row["id"] for row in defaults if row["direction"] == "expense")
        current = utcnow().date().isoformat()
        entry = {
            "description": "Exact receipt",
            "direction": "income",
            "account_id": source,
            "category_id": custom,
            "date": current,
            "amount": "0.10",
        }
        request_key = key()
        requests = await gather(
            *[owner.post(base + "/transactions", json=entry, headers=request_key) for _ in range(2)]
        )
        assert [item.status_code for item in requests] == [201, 201]
        entry_id = requests[0].json()["id"]
        assert requests[1].json()["id"] == entry_id
        assert (
            await owner.post(
                base + "/transactions",
                json={
                    **entry,
                    "amount": "0.20",
                },
                headers=request_key,
            )
        ).status_code == 409
        for invalid in ["0.001", 0.1, "0", "1000000000000.01"]:
            assert (
                await owner.post(
                    base + "/transactions",
                    json={
                        **entry,
                        "amount": invalid,
                    },
                    headers=key(),
                )
            ).status_code == 422
        assert (
            await owner.post(
                base + "/transactions",
                json={
                    **entry,
                    "account_id": foreign_id,
                },
                headers=key(),
            )
        ).status_code == 404
        debit = (
            await owner.post(
                base + "/transactions",
                json={
                    **entry,
                    "direction": "expense",
                    "category_id": expense,
                    "amount": "0.03",
                    "description": "Expense for fixture",
                },
                headers=key(),
            )
        ).json()
        assert (
            await owner.put(
                base + f"/transactions/{entry_id}",
                json={
                    **entry,
                    "amount": "0.20",
                },
            )
        ).status_code == 200
        listing = (
            await owner.get(base + "/transactions?search=receipt&direction=income&limit=1")
        ).json()
        assert listing["total"] == 1 and listing["items"][0]["id"] == entry_id
        assert (await owner.get(base + "/transactions?limit=101")).status_code == 422
        transfer = {
            "description": "Reserve funding",
            "source_id": source,
            "destination_id": destination,
            "amount": "1.00",
            "date": current,
        }
        for target, status in [(brl, 422), (source, 422), (foreign_id, 404)]:
            assert (
                await owner.post(
                    base + "/transfers",
                    headers=key(),
                    json={
                        **transfer,
                        "destination_id": target,
                    },
                )
            ).status_code == status
        transfer_key = key()
        moved = await owner.post(base + "/transfers", headers=transfer_key, json=transfer)
        replay = await owner.post(base + "/transfers", headers=transfer_key, json=transfer)
        assert moved.status_code == 201 and replay.json()["id"] == moved.json()["id"]
        summary = (await owner.get(base + "/dashboard")).json()
        assert summary["totals"] == {"income": "0.20", "expense": "0.03", "net": "0.17"}
        assert summary["balance"] == "100000000000.18"
        assert (await owner.get(base + "/dashboard/flow")).json()["flow"] == summary["flow"]
        assert (await owner.get(base + "/dashboard/categories")).json()["categories"] == summary[
            "categories"
        ]
        assert len((await owner.get(base + "/accounts?limit=1&offset=1")).json()) == 1
        assert (await owner.get(base + "/categories?limit=101")).status_code == 422
        amounts = {item["id"]: item["balance"] for item in summary["accounts"]}
        assert amounts == {source: "99999999999.18", destination: "1.00"}
        assert (await owner.get(base + "/dashboard?currency=BRL")).json()["balance"] == "0.50"
        assert (await other.get(base + "/transactions")).status_code == 404
        for method, route in [
            ("GET", f"/transactions/{entry_id}"),
            ("DELETE", f"/transactions/{entry_id}"),
            ("DELETE", f"/transfers/{moved.json()['id']}"),
        ]:
            assert (await other.request(method, base + route)).status_code == 404
            assert (await other.request(method, foreign + route)).status_code == 404
        assert (await other.put(base + f"/transactions/{entry_id}", json=entry)).status_code == 404
        other_id = (await other.get("auth/me")).json()["id"]
        assert (
            await owner.post(
                f"organizations/{org}/members",
                json={
                    "user_id": other_id,
                    "role": "member",
                },
            )
        ).status_code == 202
        assert (await other.get(base + "/dashboard")).status_code == 200
        assert (
            await other.post(base + "/transactions", json=entry, headers=key())
        ).status_code == 403
        assert (await other.get(base + "/audit")).status_code == 403
        assert (await owner.delete(base + f"/transactions/{debit['id']}")).status_code == 204
        assert (await owner.delete(base + f"/transfers/{moved.json()['id']}")).status_code == 204
        assert (await owner.delete(base + f"/categories/{custom}")).status_code == 204
        assert (await owner.delete(base + f"/accounts/{source}")).status_code == 204
        assert (await owner.get(base + f"/transactions/{entry_id}")).json()["amount"] == "0.20"
        assert (
            await owner.post(base + "/transactions", json=entry, headers=key())
        ).status_code == 409
        assert len((await owner.get(base + "/audit")).json()) > 8
    async with client() as guest:
        assert (await guest.get(base + "/dashboard")).status_code == 401


@pytest.mark.anyio
async def test_due_occurrence_is_posted_once() -> None:
    async with client() as owner:
        await create_user(owner, email())
        org = (await owner.post("organizations", json={"name": "Recurring fixture"})).json()["id"]
        base = f"organizations/{org}/finance"
        account = (
            await owner.post(
                base + "/accounts",
                headers=key(),
                json={
                    "name": "Recurring",
                    "kind": "cash",
                    "currency": "EUR",
                    "opening_balance": "0",
                },
            )
        ).json()["id"]
        category = next(
            item["id"]
            for item in (await owner.get(base + "/categories")).json()
            if item["direction"] == "income"
        )
        current = utcnow().date().isoformat()
        rule = await owner.post(
            base + "/recurrences",
            headers=key(),
            json={
                "description": "Weekly fixture",
                "amount": "1.25",
                "account_id": account,
                "category_id": category,
                "direction": "income",
                "frequency": "weekly",
                "start_date": current,
                "end_date": current,
            },
        )
        assert rule.status_code == 201, rule.text
        results = await gather(*[owner.post(base + "/recurrences/process") for _ in range(2)])
        assert sorted(item.json()["posted"] for item in results) == [0, 1]
        assert (await owner.get(base + "/transactions")).json()["total"] == 1
        assert (await owner.get(base + "/dashboard?currency=EUR")).json()["totals"][
            "income"
        ] == "1.25"
