from typing import Any

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError, TimeoutError
from test_identity import anyio_backend as anyio_backend
from test_identity import client, create_user, email
from test_identity import database as database
from test_identity import use_database as use_database

from app.database import get_db
from app.main import app


@pytest.mark.anyio
async def test_organization_access_matrix() -> None:
    async with client() as owner, client() as admin, client() as member, client() as anon:
        people = (owner, admin, member)
        for browser in people:
            await create_user(browser, email())
        organizations = []
        for position, browser in enumerate(people):
            response = await browser.post(
                "organizations", json={"name": f"Release fixture {position}"}
            )
            assert response.status_code == 201
            organizations.append(response.json()["id"])
        root = f"organizations/{organizations[0]}"
        for browser, role in ((admin, "admin"), (member, "member")):
            actor = (await browser.get("auth/me")).json()["id"]
            response = await owner.post(root + "/members", json={"user_id": actor, "role": role})
            assert response.status_code == 202

        paths = (
            "finance/accounts",
            "finance/categories",
            "finance/transactions",
            "finance/transfers",
            "finance/recurrences",
            "finance/budgets",
            "finance/goals",
            "finance/alerts",
            "finance/scenarios",
            "finance/reports/saved",
            "intelligence/conversations",
        )
        for path in paths:
            for browser in people:
                assert (await browser.get(f"{root}/{path}")).status_code == 200
            assert (await anon.get(f"{root}/{path}")).status_code == 401
            assert (await owner.get(f"organizations/{organizations[1]}/{path}")).status_code == 404
            assert (await member.get(f"organizations/{organizations[1]}/{path}")).status_code == 404
        for path in ("finance/reports/history", "finance/imports/template"):
            assert (await owner.get(f"{root}/{path}")).status_code == 200
            assert (await admin.get(f"{root}/{path}")).status_code == 200
            assert (await member.get(f"{root}/{path}")).status_code == 403
        assert (await owner.get("ready")).json() == {"status": "ready"}


@pytest.mark.anyio
@pytest.mark.parametrize("failure", ["connection", "pool"])
async def test_readiness_returns_safe_database_outage(failure: str) -> None:
    class DatabaseDown:
        def scalar(self, statement: Any) -> None:
            if failure == "pool":
                raise TimeoutError("internal pool detail")
            raise OperationalError(None, None, RuntimeError("internal database detail"))

    prior = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = DatabaseDown
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test.local"
        ) as browser:
            response = await browser.get("/api/v1/ready")
            assert response.status_code == 503
            assert response.json() == {"error": {"code": "database_unavailable"}}
            assert response.headers["cache-control"] == "no-store"
            assert (await browser.get("/api/v1/health")).status_code == 200
    finally:
        app.dependency_overrides[get_db] = prior
