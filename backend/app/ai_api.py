from datetime import datetime
from threading import BoundedSemaphore
from time import monotonic
from typing import Annotated
from uuid import UUID

from anyio import from_thread
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert

from app.ai_finance import Answer, Question, ground, inference_prompt
from app.ai_models import AIConversation, AIMessage
from app.ai_provider import AISettings, Ollama, Provider, ProviderError
from app.finance_api import Limit, Offset, Read, reader
from app.finance_schemas import Input
from app.identity_models import RateCounter, utcnow
from app.identity_security import DB, protect_write, rejected, require_session

router = APIRouter(prefix="/api/v1/organizations/{org}/intelligence", tags=["intelligence"])
writes = [Depends(protect_write)]
settings = AISettings()
slots = BoundedSemaphore(settings.ai_max_concurrent_requests)


def provider() -> Provider:
    return Ollama(settings)


Engine = Annotated[Provider, Depends(provider)]


class ConversationTitle(Input):
    title: str = Field(min_length=1, max_length=100)

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ConversationView(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageView(BaseModel):
    id: UUID
    created_at: datetime
    question: str
    answer: Answer
    inference: str
    elapsed_ms: int


def conversation(db: DB, org: UUID, user: UUID, key: UUID, *, lock: bool = False) -> AIConversation:
    query = select(AIConversation).where(
        AIConversation.id == key,
        AIConversation.organization_id == org,
        AIConversation.user_id == user,
    )
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise rejected(404, "not_found")
    return row


def rate_limit(db: DB, org: UUID, actor: UUID) -> None:
    window = int(utcnow().timestamp()) // 900
    for scope, key, limit in (
        ("ai_user", str(actor), settings.ai_rate_limit),
        ("ai_organization", str(org), settings.ai_rate_limit * 3),
    ):
        statement = insert(RateCounter).values(scope=scope, key=key, window=window, count=1)
        count = db.scalar(
            statement.on_conflict_do_update(
                constraint="rate_scope_key",
                set_={
                    "window": window,
                    "count": case((RateCounter.window < window, 1), else_=RateCounter.count + 1),
                },
            ).returning(RateCounter.count)
        )
        if count is not None and count > limit:
            db.commit()
            raise rejected(429, "ai_rate_limit")
    db.commit()


async def question_request(request: Request) -> Question:
    if request.headers.get("content-type", "").split(";")[0].lower() != "application/json":
        raise rejected(415, "invalid_content_type")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 8192:
            raise rejected(413, "ai_body_limit")
        body.extend(chunk)
    try:
        return Question.model_validate_json(body)
    except ValidationError as exc:
        raise rejected(422, "invalid_input") from exc


Incoming = Annotated[Question, Depends(question_request)]


@router.get("/status")
def status(db: DB, _access: Read, engine: Engine) -> dict[str, bool]:
    db.rollback()
    return {"enabled": settings.ai_enabled, "available": settings.ai_enabled and engine.available()}


@router.get("/conversations", response_model=list[ConversationView])
def list_conversations(
    org: UUID, db: DB, access: Read, limit: Limit = 30, offset: Offset = 0
) -> list[AIConversation]:
    return list(
        db.scalars(
            select(AIConversation)
            .where(AIConversation.organization_id == org, AIConversation.user_id == access.user_id)
            .order_by(AIConversation.updated_at.desc(), AIConversation.id)
            .limit(limit)
            .offset(offset)
        )
    )


@router.post(
    "/conversations", dependencies=writes, status_code=201, response_model=ConversationView
)
def create(org: UUID, data: ConversationTitle, db: DB, access: Read) -> AIConversation:
    count = db.scalar(
        select(func.count())
        .select_from(AIConversation)
        .where(AIConversation.organization_id == org, AIConversation.user_id == access.user_id)
    )
    if count is not None and count >= 100:
        raise rejected(409, "ai_conversation_limit")
    row = AIConversation(organization_id=org, user_id=access.user_id, title=data.title)
    db.add(row)
    db.commit()
    return row


@router.patch("/conversations/{key}", dependencies=writes, response_model=ConversationView)
def rename(org: UUID, key: UUID, data: ConversationTitle, db: DB, access: Read) -> AIConversation:
    row = conversation(db, org, access.user_id, key, lock=True)
    row.title, row.updated_at = data.title, utcnow()
    db.commit()
    return row


@router.delete("/conversations/{key}", dependencies=writes, status_code=204)
def delete(org: UUID, key: UUID, db: DB, access: Read) -> None:
    db.delete(conversation(db, org, access.user_id, key, lock=True))
    db.commit()


@router.get("/conversations/{key}/messages", response_model=list[MessageView])
def messages(
    org: UUID, key: UUID, db: DB, access: Read, limit: Limit = 20, offset: Offset = 0
) -> list[AIMessage]:
    conversation(db, org, access.user_id, key)
    return list(
        db.scalars(
            select(AIMessage)
            .where(AIMessage.conversation_id == key)
            .order_by(AIMessage.created_at.desc(), AIMessage.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )


@router.get("/conversations/{key}/messages/{message}/sources", response_model=Answer)
def sources(org: UUID, key: UUID, message: UUID, db: DB, access: Read) -> dict[str, object]:
    conversation(db, org, access.user_id, key)
    row = db.scalar(
        select(AIMessage).where(AIMessage.id == message, AIMessage.conversation_id == key)
    )
    if row is None:
        raise rejected(404, "not_found")
    return row.answer


@router.post(
    "/conversations/{key}/messages",
    dependencies=writes,
    response_model=MessageView,
    status_code=201,
)
def ask(
    org: UUID, key: UUID, request: Request, data: Incoming, db: DB, access: Read, engine: Engine
) -> AIMessage:
    started = monotonic()
    actor = access.user_id
    conversation(db, org, actor, key)
    rate_limit(db, org, actor)
    if not slots.acquire(blocking=False):
        raise rejected(429, "ai_busy")
    try:
        last = db.scalar(
            select(AIMessage)
            .where(AIMessage.conversation_id == key)
            .order_by(AIMessage.created_at.desc(), AIMessage.id.desc())
            .limit(1)
        )
        previous = Answer.model_validate(last.answer).intent if last else None
        answer = ground(db, org, data, previous)
        # No transaction, row locks or pooled connection are held during inference.
        db.rollback()
        if from_thread.run(request.is_disconnected):
            raise rejected(499, "ai_cancelled")
        inference = "skipped"
        if answer.status == "grounded":
            inference = "disabled"
            if settings.ai_enabled:
                context, options = inference_prompt(answer)
                try:
                    suggestion = engine.recommend(context, options)
                    if suggestion not in options:
                        raise ProviderError("invalid_output")
                    answer.suggestion = suggestion
                    inference = "local"
                except ProviderError as error:
                    inference = error.code
        if from_thread.run(request.is_disconnected):
            raise rejected(499, "ai_cancelled")
        reader(org, db, require_session(request, db))
        row = conversation(db, org, actor, key, lock=True)
        count = db.scalar(
            select(func.count()).select_from(AIMessage).where(AIMessage.conversation_id == key)
        )
        if count is not None and count >= 200:
            raise rejected(409, "ai_message_limit")
        row.updated_at = utcnow()
        result = AIMessage(
            conversation_id=key,
            question=data.question,
            answer=answer.model_dump(mode="json"),
            inference=inference,
            elapsed_ms=int((monotonic() - started) * 1000),
        )
        db.add(result)
        db.commit()
        return result
    finally:
        slots.release()
