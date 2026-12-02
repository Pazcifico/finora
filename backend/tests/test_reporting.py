import csv
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO, StringIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from test_finance import key
from test_identity import anyio_backend as anyio_backend
from test_identity import client, create_user, email
from test_identity import database as database
from test_identity import use_database as use_database

from app.identity_models import utcnow
from app.report_documents import csv_text, document, exact_excel
from app.report_schemas import ReportDocument, ReportFilter
from app.report_service import comparison_range


def test_previous_year_and_formula_guards() -> None:
    values = ReportFilter.model_validate(
        {
            "kind": "cash_flow",
            "currency": "USD",
            "start": "2024-02-29",
            "end": "2024-03-01",
            "compare": "year",
        }
    )
    assert comparison_range(values) == (date(2023, 2, 28), date(2023, 3, 1))
    assert csv_text(" \t=4+4") == "' \t=4+4"
    assert csv_text("＠fixture") == "'＠fixture"
    assert exact_excel(Decimal("12.25"))
    assert not exact_excel(Decimal("12.23"))
    assert not exact_excel(Decimal("9999999999999999.25"))


def test_large_exact_workbook_and_multipage_pdf() -> None:
    amount = "9999999999999999.99"
    report = ReportDocument.model_validate(
        {
            "kind": "transactions",
            "currency": "EUR",
            "start": "2026-01-01",
            "end": "2026-02-01",
            "source": "actual",
            "comparison": None,
            "more": False,
            "trend": [],
            "metrics": [
                {"key": "net", "value": amount, "previous": None, "delta": None, "percent": None}
            ],
            "columns": [{"key": "description", "type": "text"}, {"key": "amount", "type": "money"}],
            "rows": [[f"São João {index}", amount] for index in range(120)],
        }
    )
    xlsx = document(report, "Finora QA", utcnow(), "xlsx", "pt-BR")
    assert load_workbook(BytesIO(xlsx))["Transações"]["B121"].value == amount
    pdf = document(report, "Finora QA", utcnow(), "pdf", "pt-BR")
    pages = PdfReader(BytesIO(pdf)).pages
    assert len(pages) > 1
    assert "Página 2" in pages[1].extract_text()
    assert "São João 119" in "".join(page.extract_text() for page in pages)


@pytest.mark.anyio
async def test_reports_exports_and_permissions() -> None:
    async with client() as owner, client() as guest:
        await create_user(owner, email())
        await create_user(guest, email())
        org = (await owner.post("organizations", json={"name": "Organização São João"})).json()[
            "id"
        ]
        other = (await guest.post("organizations", json={"name": "Other org"})).json()["id"]
        base = f"organizations/{org}/finance"
        peer = f"organizations/{other}/finance"
        now = utcnow().date()
        start = now - timedelta(days=29)
        params = {
            "kind": "transactions",
            "currency": "USD",
            "start": start.isoformat(),
            "end": now.isoformat(),
            "compare": "previous",
        }
        payload = {"kind": "cash", "currency": "USD", "opening_balance": "0.00"}
        account = (
            await owner.post(
                base + "/accounts", json={**payload, "name": "Conta operação"}, headers=key()
            )
        ).json()["id"]
        reserve = (
            await owner.post(base + "/accounts", json={**payload, "name": "Reserva"}, headers=key())
        ).json()["id"]
        brl = (
            await owner.post(
                base + "/accounts",
                json={**payload, "name": "BRL", "currency": "BRL"},
                headers=key(),
            )
        ).json()["id"]
        foreign = (
            await guest.post(peer + "/accounts", json={**payload, "name": "Other"}, headers=key())
        ).json()["id"]
        cats = (await owner.get(base + "/categories")).json()
        income = next(item["id"] for item in cats if item["direction"] == "income")
        expense = next(item["id"] for item in cats if item["direction"] == "expense")
        row = {
            "account_id": account,
            "category_id": income,
            "direction": "income",
            "date": now.isoformat(),
            "description": '=HYPERLINK("https://example.test")',
            "notes": "São João · Café",
            "amount": "123.45",
        }
        assert (
            await owner.post(base + "/transactions", json=row, headers=key())
        ).status_code == 201
        assert (
            await owner.post(
                base + "/transactions",
                json={
                    **row,
                    "description": "Prior income",
                    "date": (start - timedelta(days=1)).isoformat(),
                    "amount": "100.00",
                },
                headers=key(),
            )
        ).status_code == 201
        canceled = await owner.post(
            base + "/transactions",
            json={
                **row,
                "description": "Cancelado",
                "category_id": expense,
                "direction": "expense",
                "amount": "90.00",
            },
            headers=key(),
        )
        assert (
            await owner.delete(base + f"/transactions/{canceled.json()['id']}")
        ).status_code == 204
        assert (
            await owner.post(base + "/transactions", json={**row, "account_id": brl}, headers=key())
        ).status_code == 201
        assert (
            await owner.post(
                base + "/transfers",
                json={
                    "source_id": account,
                    "destination_id": reserve,
                    "date": now.isoformat(),
                    "amount": "5.00",
                    "description": "Movimento interno",
                },
                headers=key(),
            )
        ).status_code == 201
        preview = await owner.post(base + "/reports/query", json=params)
        assert preview.status_code == 200, preview.text
        report = preview.json()
        assert len(report["rows"]) == 1
        totals = {metric["key"]: metric for metric in report["metrics"]}
        assert totals["income"]["value"] == "123.45"
        assert totals["income"]["previous"] == "100.00"
        assert totals["income"]["percent"] == "23.45"
        assert totals["expense"]["percent"] is None
        assert (await owner.get(base + "/dashboard")).json()["totals"]["net"] == totals["net"][
            "value"
        ]
        for kind in [
            "income_expense",
            "cash_flow",
            "accounts",
            "categories",
            "transfers",
            "budgets",
            "goals",
            "planning",
        ]:
            view = await owner.post(
                base + "/reports/query", json={**params, "kind": kind, "compare": "none"}
            )
            assert view.status_code == 200, view.text
        foreign_filter = await owner.post(
            base + "/reports/query", json={**params, "account_id": foreign}
        )
        assert foreign_filter.status_code == 404
        saved_request = {"name": "My report", "filters": params}
        saved_key = key()
        saved = await owner.post(base + "/reports/saved", json=saved_request, headers=saved_key)
        assert saved.status_code == 201
        replay = await owner.post(base + "/reports/saved", json=saved_request, headers=saved_key)
        assert replay.status_code == 201 and replay.json()["id"] == saved.json()["id"]
        duplicate_name = await owner.post(
            base + "/reports/saved", json={"name": "MY REPORT", "filters": params}, headers=key()
        )
        assert duplicate_name.status_code == 409
        assert duplicate_name.json() == {"error": {"code": "report_name_conflict"}}
        assert (
            await owner.put(
                base + f"/reports/saved/{saved.json()['id']}",
                json={
                    "name": "Updated report",
                    "filters": params,
                },
            )
        ).status_code == 200
        for format in ("csv", "xlsx", "pdf"):
            response = await owner.post(
                base + "/reports/export",
                json={"filters": params, "format": format, "locale": "pt-BR"},
            )
            assert response.status_code == 200, response.text
            assert response.headers["content-disposition"].endswith(f'.{format}"')
            if format == "csv":
                rows = list(csv.DictReader(StringIO(response.content.decode("utf-8-sig"))))
                assert any(
                    item["metric"] == "income" and item["value"] == "123.45" for item in rows
                )
                assert any(item["description"].startswith("'=HYPERLINK") for item in rows)
            elif format == "xlsx":
                workbook = load_workbook(BytesIO(response.content))
                sheet = workbook["Transações"]
                assert sheet["B2"].data_type == "s" and sheet["B2"].value.startswith("=HYPERLINK")
                assert sheet["F2"].value == "123.45" and sheet.freeze_panes == "A2"
            else:
                pages = PdfReader(BytesIO(response.content)).pages
                text = " ".join(page.extract_text() for page in pages)
                assert "Organização São João" in text and "123.45" in text and "Página 1" in text
        history = (await owner.get(base + "/reports/history")).json()
        assert len(history) == 3
        assert all(row["status"] == "generated" for row in history)
        stale = await owner.post(
            base + "/reports/export",
            json={"filters": params, "format": "csv", "revision": "stale-revision"},
        )
        assert stale.status_code == 409
        assert stale.json() == {"error": {"code": "report_snapshot_changed"}}
        assert (await owner.get(base + "/reports/history")).json()[0]["status"] == "failed"
        assert (await guest.get(peer + f"/reports/history/{history[0]['id']}")).status_code == 404
        assert (await guest.get(base + "/reports/history")).status_code == 404
        user = (await guest.get("auth/me")).json()["id"]
        await owner.post(f"organizations/{org}/members", json={"user_id": user, "role": "member"})
        assert (await guest.post(base + "/reports/query", json=params)).status_code == 200
        assert (
            await guest.post(base + "/reports/export", json={"filters": params, "format": "csv"})
        ).status_code == 403
        assert (await guest.get(base + "/reports/history")).status_code == 403


@pytest.mark.anyio
async def test_csv_preview_confirmation_limits_and_atomicity() -> None:
    async with client() as owner:
        await create_user(owner, email())
        org = (await owner.post("organizations", json={"name": "CSV fixture"})).json()["id"]
        base = f"organizations/{org}/finance"
        account = (
            await owner.post(
                base + "/accounts",
                headers=key(),
                json={
                    "name": "Cash",
                    "kind": "cash",
                    "currency": "USD",
                    "opening_balance": "0.00",
                },
            )
        ).json()["id"]
        category = next(
            row["id"]
            for row in (await owner.get(base + "/categories")).json()
            if row["direction"] == "income"
        )
        template = await owner.get(base + "/imports/template")
        columns = template.text.strip().split(",")
        now = utcnow().date().isoformat()
        row = f"{now},Receita de café,15.25,USD,income,{account},{category},Notas"
        body = {
            "content": template.text + row + "\r\n",
            "mapping": {column: column for column in columns},
        }
        pre = await owner.post(base + "/imports/preview", json=body)
        assert pre.status_code == 200, pre.text
        assert pre.json()["valid"] == 1
        assert (await owner.get(base + "/transactions")).json()["total"] == 0
        assert (await owner.post(base + "/imports/confirm", json=body)).status_code == 409
        invalid = {**body, "content": body["content"] + row.replace("15.25", "15.250") + "\r\n"}
        pre_invalid = await owner.post(base + "/imports/preview", json=invalid)
        assert pre_invalid.json()["rejected"] == 1 and pre_invalid.json()["token"] is None
        assert (
            await owner.post(
                base + "/imports/confirm",
                json={
                    **invalid,
                    "preview_token": pre.json()["token"],
                },
            )
        ).status_code == 409
        assert (await owner.get(base + "/transactions")).json()["total"] == 0
        accepted = {**body, "preview_token": pre.json()["token"]}
        first = await owner.post(base + "/imports/confirm", json=accepted)
        assert first.status_code == 200, first.text
        second = await owner.post(base + "/imports/confirm", json=accepted)
        assert first.json()["id"] == second.json()["id"] and second.json()["replayed"]
        duplicate = await owner.post(base + "/imports/preview", json=body)
        assert duplicate.json()["rows"][0]["errors"] == ["duplicate"]
        assert (
            await owner.post(
                base + "/imports/preview", json={**body, "content": "a" * (512 * 1024 + 1)}
            )
        ).status_code == 413
        assert (
            await owner.post(
                base + "/imports/preview",
                json={**body, "content": template.text + (row + "\n") * 501},
            )
        ).status_code == 413
        assert (await owner.get(base + "/transactions")).json()["total"] == 1
