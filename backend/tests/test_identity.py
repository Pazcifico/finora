import os
from collections.abc import Generator
from datetime import timedelta
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import create_engine, inspect, select, update
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from app.database import get_db
from app.identity_models import LoginSession, SecurityAuditEvent, User, utcnow
from app.identity_security import COOKIE
from app.main import app

HEADERS = {"Origin": "http://localhost:5173", "X-Finora-CSRF": "1"}
PASSWORD = token_urlsafe(24)
NEW_PASSWORD = token_urlsafe(24)


@pytest.fixture(scope="module")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="module")
def database() -> Generator[Engine, None, None]:
    url = os.environ.get("FINORA_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set FINORA_TEST_DATABASE_URL for the isolated PostgreSQL integration suite")
    if make_url(url).database != "finora_identity_test":
        pytest.fail("Identity tests require the dedicated finora_identity_test database")
    engine = create_engine(url)
    with engine.connect() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        command.check(config)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def use_database(database: Engine) -> Generator[None, None, None]:
    def isolated_session() -> Generator[Session, None, None]:
        with Session(database) as session:
            yield session

    app.dependency_overrides[get_db] = isolated_session
    yield
    app.dependency_overrides.pop(get_db, None)


def client() -> AsyncClient:
    peer = str(uuid4())
    return AsyncClient(
        transport=ASGITransport(app=app, client=(peer, 1234)),
        base_url="http://test.local/api/v1/",
        headers=HEADERS,
    )


def email() -> str:
    return f"{uuid4().hex}@example.com"


async def create_user(browser: AsyncClient, address: str) -> None:
    response = await browser.post(
        "auth/register", json={"name": "Test account", "email": address, "password": PASSWORD}
    )
    assert response.status_code == 202
    response = await browser.post("auth/login", json={"email": address, "password": PASSWORD})
    assert response.status_code == 204


@pytest.mark.anyio
async def test_registration_and_generic_authentication_errors(database: Engine) -> None:
    address = email()
    async with client() as browser:
        assert (await browser.get("auth/me")).status_code == 401
        invalid = {"name": "Test account", "email": address, "password": "short"}
        response = await browser.post("auth/register", json=invalid)
        assert response.status_code == 422
        assert response.json() == {"error": {"code": "invalid_input"}}
        valid = {**invalid, "password": PASSWORD}
        first = await browser.post("auth/register", json=valid)
        duplicate = await browser.post("auth/register", json={**valid, "email": address.upper()})
        assert first.status_code == duplicate.status_code == 202
        assert first.json() == duplicate.json()
        assert COOKIE not in browser.cookies
        wrong = await browser.post("auth/login", json={"email": address, "password": "wrong"})
        unknown = await browser.post("auth/login", json={"email": email(), "password": "wrong"})
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()
        logged = await browser.post("auth/login", json={"email": address, "password": PASSWORD})
        assert logged.status_code == 204
        assert "httponly" in logged.headers["set-cookie"].lower()
        assert "samesite=lax" in logged.headers["set-cookie"].lower()
        info = await browser.get("auth/me")
        assert set(info.json()) == {"id", "email", "name", "active_organization_id"}
        assert info.headers["cache-control"] == "no-store"
        assert (await browser.post("auth/logout")).status_code == 204
        assert (await browser.get("auth/me")).status_code == 401
    with Session(database) as db:
        saved = db.scalar(select(User).where(User.email == address))
        assert saved is not None
        assert saved.password_hash.startswith("$argon2id$")
        assert saved.password_hash != PASSWORD


@pytest.mark.anyio
async def test_session_rotation_revocation_expiry_and_audit(database: Engine) -> None:
    address = email()
    async with client() as first, client() as second:
        await create_user(first, address)
        assert (
            await second.post("auth/login", json={"email": address, "password": PASSWORD})
        ).is_success
        listing = (await first.get("auth/sessions")).json()
        other = next(row for row in listing if not row["current"])
        assert (await first.delete(f"auth/sessions/{other['id']}")).status_code == 204
        assert (await second.get("auth/me")).status_code == 401
        assert (
            await second.post("auth/login", json={"email": address, "password": PASSWORD})
        ).is_success
        current = first.cookies[COOKIE]
        response = await first.post(
            "auth/password",
            json={
                "current_password": "incorrect",
                "new_password": NEW_PASSWORD,
            },
        )
        assert response.status_code == 400
        response = await first.post(
            "auth/password",
            json={
                "current_password": PASSWORD,
                "new_password": NEW_PASSWORD,
            },
        )
        assert response.status_code == 204
        assert current != first.cookies[COOKIE]
        assert (await second.get("auth/me")).status_code == 401
        with Session(database) as db:
            user = db.scalar(select(User).where(User.email == address))
            assert user is not None
            now = utcnow()
            db.execute(
                update(LoginSession)
                .where(LoginSession.user_id == user.id, LoginSession.revoked_at.is_(None))
                .values(created_at=now - timedelta(hours=2), expires_at=now - timedelta(hours=1))
            )
            db.commit()
            audit = set(
                db.scalars(
                    select(SecurityAuditEvent.event).where(SecurityAuditEvent.user_id == user.id)
                )
            )
            assert {"login_succeeded", "session_revoked", "password_changed"} <= audit
        assert (await first.get("auth/me")).status_code == 401
        assert (
            await first.post("auth/login", json={"email": address, "password": PASSWORD})
        ).status_code == 401
        assert (
            await first.post("auth/login", json={"email": address, "password": NEW_PASSWORD})
        ).status_code == 204


@pytest.mark.anyio
async def test_two_tenants_memberships_and_roles() -> None:
    first_email, second_email = email(), email()
    async with client() as first, client() as second:
        await create_user(first, first_email)
        await create_user(second, second_email)
        alpha_response = await first.post("organizations", json={"name": "Alpha"})
        beta_response = await second.post("organizations", json={"name": "Beta"})
        assert alpha_response.status_code == beta_response.status_code == 201
        alpha, beta = alpha_response.json(), beta_response.json()
        assert (await first.get("organizations")).json() == [alpha]
        assert (await second.get("organizations")).json() == [beta]
        assert (await first.get(f"organizations/{beta['id']}/members")).status_code == 404
        assert (await second.post(f"organizations/{alpha['id']}/select")).status_code == 404
        assert (await first.get("organizations/not-a-uuid/members")).status_code == 422
        first_id = (await first.get("auth/me")).json()["id"]
        second_id = (await second.get("auth/me")).json()["id"]
        second_session = (await second.get("auth/sessions")).json()[0]["id"]
        assert (await first.delete(f"auth/sessions/{second_session}")).status_code == 404
        assert (
            await first.post(
                f"organizations/{alpha['id']}/members",
                json={
                    "user_id": second_id,
                    "role": "owner",
                },
            )
        ).status_code == 422
        assert (
            await first.post(
                f"organizations/{alpha['id']}/members",
                json={
                    "user_id": second_id,
                    "role": "admin",
                },
            )
        ).status_code == 202
        assert (await second.post(f"organizations/{alpha['id']}/select")).status_code == 204
        assert (await second.get("auth/me")).json()["active_organization_id"] == alpha["id"]
        assert (await second.get(f"organizations/{alpha['id']}/members")).status_code == 200
        assert (
            await second.post(
                f"organizations/{alpha['id']}/members",
                json={
                    "user_id": first_id,
                    "role": "member",
                },
            )
        ).status_code == 403
        assert (await first.get(f"organizations/{beta['id']}/members")).status_code == 404
        added = await second.post(
            f"organizations/{beta['id']}/members", json={"user_id": first_id, "role": "member"}
        )
        assert added.status_code == 202
        assert (await first.post(f"organizations/{beta['id']}/select")).status_code == 204
        assert (await first.get(f"organizations/{beta['id']}/members")).status_code == 403


@pytest.mark.anyio
async def test_csrf_and_account_throttle() -> None:
    address = email()
    async with client() as first, client() as second:
        await create_user(first, address)
        assert (
            await first.post("auth/logout", headers={"Origin": "https://other.example"})
        ).status_code == 403
        assert (await first.post("auth/logout", headers={"X-Finora-CSRF": ""})).status_code == 403
        assert (await first.get("auth/me")).status_code == 200
        for _ in range(7):
            assert (
                await second.post("auth/login", json={"email": address, "password": "wrong"})
            ).status_code == 401
        blocked = await second.post("auth/login", json={"email": address, "password": PASSWORD})
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"] == "900"


def test_migration_tables_and_constraints(database: Engine) -> None:
    schema = inspect(database)
    assert {
        "users",
        "organizations",
        "organization_memberships",
        "sessions",
        "security_audit_events",
        "auth_rate_counters",
        "alembic_version",
    } <= set(schema.get_table_names())
    assert len(schema.get_foreign_keys("organization_memberships")) == 2
    assert schema.get_pk_constraint("organization_memberships")["constrained_columns"] == [
        "organization_id",
        "user_id",
    ]
    assert schema.get_check_constraints("sessions")[0]["name"] == "session_valid_expiry"
