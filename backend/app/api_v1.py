from typing import cast
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.finance_service import seed_categories
from app.identity_models import LoginSession, Membership, Organization, User, utcnow
from app.identity_schemas import (
    Accepted,
    Login,
    MemberInput,
    MemberView,
    OrganizationInput,
    OrganizationView,
    PasswordChange,
    Profile,
    Register,
    Role,
    SessionView,
)
from app.identity_security import (
    DB,
    CurrentSession,
    audit,
    clear_cookie,
    hasher,
    issue_session,
    lookup_session,
    protect_write,
    rate_limit,
    rejected,
    require_session,
    session_cookie,
    verify,
)

router = APIRouter(prefix="/api/v1")
writes = [Depends(protect_write)]


def role_value(role: str) -> Role:
    if role == "owner" or role == "admin" or role == "member":
        return cast(Role, role)
    raise RuntimeError("Invalid membership role")


def membership(db: DB, user: UUID, org: UUID) -> Membership:
    result = db.get(Membership, (org, user))
    if result is None:
        raise rejected(404, "organization_not_found")
    return result


@router.post("/auth/register", status_code=202, tags=["authentication"], dependencies=writes)
def register(data: Register, request: Request, db: DB) -> Accepted:
    rate_limit(db, request, "register", 10)
    db.execute(
        insert(User)
        .values(
            name=data.name,
            email=data.email.lower(),
            password_hash=hasher.hash(data.password),
        )
        .on_conflict_do_nothing(index_elements=[User.email])
    )
    db.commit()
    return Accepted()


@router.post("/auth/login", status_code=204, tags=["authentication"], dependencies=writes)
def login(data: Login, request: Request, response: Response, db: DB) -> None:
    email = data.email.lower()
    rate_limit(db, request, "login", 40, email)
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if not verify(data.password, user.password_hash if user else None) or user is None:
        audit(db, "login_rejected")
        db.commit()
        raise rejected(401, "invalid_credentials")
    existing = lookup_session(request, db)
    if existing and existing.user_id == user.id:
        existing.revoked_at = utcnow()
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(data.password)
    token = issue_session(db, user.id)
    audit(db, "login_succeeded", user.id)
    db.commit()
    session_cookie(response, token)


@router.post("/auth/logout", status_code=204, tags=["authentication"], dependencies=writes)
def logout(response: Response, db: DB, session: CurrentSession) -> None:
    session.revoked_at = utcnow()
    audit(db, "logout", session.user_id)
    db.commit()
    clear_cookie(response)


@router.get("/auth/me", tags=["authentication"])
def profile(db: DB, session: CurrentSession) -> Profile:
    user = db.get_one(User, session.user_id)
    active = session.active_organization_id
    if active and db.get(Membership, (active, user.id)) is None:
        active = None
    return Profile(id=user.id, name=user.name, email=user.email, active_organization_id=active)


@router.get("/auth/sessions", tags=["authentication"])
def sessions(db: DB, session: CurrentSession) -> list[SessionView]:
    records = db.scalars(
        select(LoginSession)
        .where(
            LoginSession.user_id == session.user_id,
            LoginSession.revoked_at.is_(None),
            LoginSession.expires_at > utcnow(),
        )
        .order_by(LoginSession.created_at.desc())
    )
    return [
        SessionView(
            id=record.id,
            created_at=record.created_at,
            expires_at=record.expires_at,
            current=record.id == session.id,
        )
        for record in records
    ]


@router.delete(
    "/auth/sessions/{session_id}", status_code=204, tags=["authentication"], dependencies=writes
)
def revoke(session_id: UUID, response: Response, db: DB, session: CurrentSession) -> None:
    target = db.scalar(
        select(LoginSession).where(
            LoginSession.id == session_id,
            LoginSession.user_id == session.user_id,
            LoginSession.revoked_at.is_(None),
            LoginSession.expires_at > utcnow(),
        )
    )
    if target is None:
        raise rejected(404, "session_not_found")
    target.revoked_at = utcnow()
    audit(db, "session_revoked", session.user_id)
    db.commit()
    if target.id == session.id:
        clear_cookie(response)


@router.post("/auth/password", status_code=204, tags=["authentication"], dependencies=writes)
def change_password(
    data: PasswordChange, request: Request, response: Response, db: DB, session: CurrentSession
) -> None:
    user_id = session.user_id
    rate_limit(db, request, "password", 20, str(user_id))
    # Rate limiting commits its own counter. Acquire a fresh, serialized session.
    session = require_session(request, db)
    user = db.get_one(User, user_id)
    if not verify(data.current_password, user.password_hash):
        audit(db, "password_rejected", user_id)
        db.commit()
        raise rejected(400, "invalid_credentials")
    user.password_hash = hasher.hash(data.new_password)
    db.execute(
        update(LoginSession)
        .where(LoginSession.user_id == user_id, LoginSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    active = session.active_organization_id
    if active and db.get(Membership, (active, user_id)) is None:
        active = None
    token = issue_session(db, user_id, active)
    audit(db, "password_changed", user_id)
    db.commit()
    session_cookie(response, token)


@router.post("/organizations", status_code=201, tags=["organizations"], dependencies=writes)
def create_org(data: OrganizationInput, db: DB, session: CurrentSession) -> OrganizationView:
    org = Organization(name=data.name)
    db.add(org)
    db.flush()
    db.add(Membership(organization_id=org.id, user_id=session.user_id, role="owner"))
    seed_categories(db, org.id)
    session.active_organization_id = org.id
    audit(db, "organization_created", session.user_id, org.id)
    result = OrganizationView(id=org.id, name=org.name, role="owner")
    db.commit()
    return result


@router.get("/organizations", tags=["organizations"])
def list_orgs(db: DB, session: CurrentSession) -> list[OrganizationView]:
    records = db.execute(
        select(Organization, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == session.user_id)
        .order_by(Organization.name, Organization.id)
    )
    return [
        OrganizationView(id=org.id, name=org.name, role=role_value(role)) for org, role in records
    ]


@router.post(
    "/organizations/{org_id}/select", status_code=204, tags=["organizations"], dependencies=writes
)
def select_org(org_id: UUID, db: DB, session: CurrentSession) -> None:
    membership(db, session.user_id, org_id)
    session.active_organization_id = org_id
    db.commit()


@router.get("/organizations/{org_id}/members", tags=["organizations"])
def list_members(org_id: UUID, db: DB, session: CurrentSession) -> list[MemberView]:
    if membership(db, session.user_id, org_id).role == "member":
        raise rejected(403, "forbidden")
    records = db.execute(
        select(User, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == org_id)
        .order_by(User.name, User.id)
    )
    return [MemberView(id=user.id, name=user.name, role=role_value(role)) for user, role in records]


@router.post(
    "/organizations/{org_id}/members", status_code=202, tags=["organizations"], dependencies=writes
)
def add_member(
    org_id: UUID, data: MemberInput, request: Request, db: DB, session: CurrentSession
) -> Accepted:
    if membership(db, session.user_id, org_id).role != "owner":
        raise rejected(403, "forbidden")
    rate_limit(db, request, "membership", 30, str(session.user_id))
    session = require_session(request, db)
    if membership(db, session.user_id, org_id).role != "owner":
        raise rejected(403, "forbidden")
    target = db.scalar(select(User.id).where(User.id == data.user_id))
    if target is not None:
        result = db.scalar(
            insert(Membership)
            .values(
                organization_id=org_id,
                user_id=target,
                role=data.role,
            )
            .on_conflict_do_nothing()
            .returning(Membership.user_id)
        )
        if result is not None:
            audit(db, "membership_added", session.user_id, org_id)
    db.commit()
    return Accepted()
