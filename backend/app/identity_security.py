import hashlib
import hmac
from datetime import timedelta
from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.identity_models import LoginSession, RateCounter, SecurityAuditEvent, User, utcnow

DB = Annotated[Session, Depends(get_db)]
settings = get_settings()
hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(token_urlsafe(32))
COOKIE = "__Host-finora_session" if settings.cookie_secure else "finora_session"


def rejected(status: int, code: str) -> HTTPException:
    return HTTPException(status, detail=code)


def protect_write(request: Request) -> None:
    if (
        request.headers.get("origin") not in settings.allowed_origins
        or request.headers.get("x-finora-csrf") != "1"
    ):
        raise rejected(403, "csrf_rejected")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def audit(db: Session, event: str, user: UUID | None = None, org: UUID | None = None) -> None:
    db.add(SecurityAuditEvent(event=event, user_id=user, organization_id=org))


def rate_limit(
    db: Session, request: Request, scope: str, limit: int, account: str | None = None
) -> None:
    window = int(utcnow().timestamp()) // 900
    peer = request.client.host if request.client else "unknown"
    keys = [(scope + "_peer", peer, limit)]
    if account is not None:
        keys.append((scope + "_account", account, min(limit, 8)))
    for bucket, value, maximum in keys:
        key = hmac.new(settings.secret_key.encode(), value.encode(), "sha256").hexdigest()
        statement = insert(RateCounter).values(scope=bucket, key=key, window=window, count=1)
        count = db.scalar(
            statement.on_conflict_do_update(
                constraint="rate_scope_key",
                set_={
                    "window": window,
                    "count": case(
                        (RateCounter.window < window, 1),
                        else_=RateCounter.count + 1,
                    ),
                },
            ).returning(RateCounter.count)
        )
        if count is not None and count > maximum:
            audit(db, "auth_rate_limited")
            db.commit()
            raise HTTPException(429, detail="rate_limited", headers={"Retry-After": "900"})
    db.commit()


def verify(password: str, saved: str | None) -> bool:
    try:
        result = hasher.verify(saved or DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return result and saved is not None


def lookup_session(request: Request, db: Session, *, lock: bool = False) -> LoginSession | None:
    token = request.cookies.get(COOKIE, "")
    if len(token) != 43 or not token.isascii():
        return None
    query = select(LoginSession).where(
        LoginSession.digest == digest(token),
        LoginSession.revoked_at.is_(None),
        LoginSession.expires_at > utcnow(),
    )
    return db.scalar(
        query.with_for_update().execution_options(populate_existing=True) if lock else query
    )


def require_session(request: Request, db: DB) -> LoginSession:
    session = lookup_session(request, db)
    if session is not None and request.method != "GET":
        # All session mutations lock the user before locking any of their sessions.
        db.scalar(select(User.id).where(User.id == session.user_id).with_for_update())
        session = lookup_session(request, db, lock=True)
    if session is None:
        raise rejected(401, "authentication_required")
    return session


CurrentSession = Annotated[LoginSession, Depends(require_session)]


def issue_session(db: Session, user_id: UUID, org: UUID | None = None) -> str:
    token = token_urlsafe(32)
    now = utcnow()
    db.add(
        LoginSession(
            user_id=user_id,
            digest=digest(token),
            active_organization_id=org,
            created_at=now,
            expires_at=now + timedelta(seconds=settings.session_seconds),
        )
    )
    return token


def session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_seconds,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(
        COOKIE,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
        path="/",
    )
