"""Bounded API and PostgreSQL baseline for the disposable integration database."""

import asyncio
import json
import os
from collections.abc import Generator
from datetime import timedelta
from math import ceil
from time import perf_counter
from uuid import UUID

from alembic import command
from alembic.config import Config
from httpx2 import AsyncClient
from sqlalchemy import create_engine, insert, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session
from test_finance import key
from test_identity import client, create_user, email

from app.database import get_db
from app.finance_models import Entry
from app.identity_models import utcnow
from app.main import app
from app.report_schemas import IMPORT_FIELDS


async def measure(
    browser: AsyncClient,
    name: str,
    path: str,
    count: int,
    payload: dict[str, object] | None = None,
) -> None:
    timings = []
    errors = 0
    for _ in range(count):
        start = perf_counter()
        result = await (browser.get(path) if payload is None else browser.post(path, json=payload))
        timings.append((perf_counter() - start) * 1000)
        errors += int(not result.is_success)
    timings.sort()
    print(
        json.dumps(
            {
                "name": name,
                "count": count,
                "errors": errors,
                "p50_ms": round(timings[ceil(count * 0.50) - 1], 2),
                "p95_ms": round(timings[ceil(count * 0.95) - 1], 2) if count >= 20 else None,
                "p99_ms": round(timings[ceil(count * 0.99) - 1], 2) if count >= 100 else None,
                "requests_per_second": round(1000 * count / sum(timings), 2),
            }
        )
    )
    if errors:
        raise RuntimeError(f"{name} returned {errors} unsuccessful responses")


async def benchmark(engine: Engine) -> None:
    async with client() as browser:
        await create_user(browser, email())
        actor = UUID((await browser.get("auth/me")).json()["id"])
        org = UUID(
            (await browser.post("organizations", json={"name": "Fictitious benchmark"})).json()[
                "id"
            ]
        )
        root = f"organizations/{org}/finance"
        acct = UUID(
            (
                await browser.post(
                    root + "/accounts",
                    headers=key(),
                    json={
                        "currency": "USD",
                        "kind": "checking",
                        "name": "Fictitious",
                        "opening_balance": "0",
                    },
                )
            ).json()["id"]
        )
        categories = (await browser.get(root + "/categories")).json()
        expense = UUID(next(row["id"] for row in categories if row["direction"] == "expense"))
        today = utcnow().date()
        with Session(engine) as session:
            session.execute(
                insert(Entry),
                [
                    {
                        "organization_id": org,
                        "actor_id": actor,
                        "account_id": acct,
                        "category_id": expense,
                        "direction": "expense",
                        "currency": "USD",
                        "amount": "19.25",
                        "description": f"Fixture {index}",
                        "date": today - timedelta(days=index % 365),
                    }
                    for index in range(5000)
                ],
            )
            session.commit()
        with engine.begin() as connection:
            connection.exec_driver_sql("ANALYZE financial_transactions")
            plan = connection.execute(
                text(
                    "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "
                    "SELECT sum(amount) FROM financial_transactions "
                    "WHERE organization_id = :org AND currency = :currency "
                    "AND date BETWEEN :start AND :end AND cancelled_at IS NULL"
                ),
                {"org": org, "currency": "USD", "start": today - timedelta(days=6), "end": today},
            )
            print(json.dumps({"plan": plan.scalar_one()[0]}, default=str))
        filters = {
            "kind": "categories",
            "currency": "USD",
            "start": (today - timedelta(days=29)).isoformat(),
            "end": today.isoformat(),
        }
        await measure(browser, "dashboard", root + "/dashboard?currency=USD&days=30", 100)
        await measure(browser, "report", root + "/reports/query", 100, filters)
        for kind in ("pdf", "xlsx", "csv"):
            await measure(
                browser, kind, root + "/reports/export", 2, {"filters": filters, "format": kind}
            )
        csv_rows = [
            f"{today},Import fixture {index},21.25,USD,expense,{acct},{expense},"
            for index in range(50)
        ]
        await measure(
            browser,
            "csv_preview",
            root + "/imports/preview",
            20,
            {
                "content": "\n".join([",".join(IMPORT_FIELDS), *csv_rows]),
                "delimiter": ",",
                "mapping": {field: field for field in IMPORT_FIELDS},
            },
        )


def main() -> None:
    url = make_url(os.environ["FINORA_TEST_DATABASE_URL"])
    if url.host != "postgres" or url.database != "finora_identity_test":
        raise SystemExit("Use the disposable Compose integration database")
    engine = create_engine(url)
    with engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

    def sessions() -> Generator[Session, None, None]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = sessions
    try:
        asyncio.run(benchmark(engine))
    finally:
        app.dependency_overrides.pop(get_db)
        engine.dispose()


if __name__ == "__main__":
    main()
