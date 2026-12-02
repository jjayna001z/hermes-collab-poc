"""Chats with a room's agent (F-05): sessions, messages and the streamed answer.

Included into the /tenants/{tenant} router (routes/tenants.py), so the membership check of
F-04 runs before any of these. On top of that, every chat and run is checked to belong to
the logged-in user in this room: people in one room share one Hermes and one key, so Hermes
itself cannot keep them apart. Someone else's chat or run looks exactly like a missing one (404).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.config import setting
from app.deps import DB, CurrentUser, MemberTenant
from app.hermes import Hermes
from app.models import ChatRun, ChatSession, Tenant, User

router = APIRouter(tags=["chat"])

TITLE_LENGTH = 60
# no-transform: nothing between here and the browser may compress or buffer the stream
SSE_HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}


def room_hermes(request: Request, room: MemberTenant) -> Hermes:
    state = request.app.state
    key = state.encryption_key or setting("APP_ENCRYPTION_KEY")
    return Hermes(room, key, transport=state.hermes_transport)


RoomHermes = Annotated[Hermes, Depends(room_hermes)]


def own_chat(db, room: Tenant, user: User, chat_id: int) -> ChatSession:
    chat = db.scalar(
        select(ChatSession).where(
            ChatSession.id == chat_id,
            ChatSession.tenant_id == room.id,
            ChatSession.user_id == user.id,
        )
    )
    if chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    return chat


def own_run(db, room: Tenant, user: User, run_id: str) -> ChatRun:
    run = db.scalar(
        select(ChatRun)
        .join(ChatSession, ChatSession.id == ChatRun.chat_session_id)
        .where(
            ChatRun.run_id == run_id,
            ChatSession.tenant_id == room.id,
            ChatSession.user_id == user.id,
        )
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


class ChatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime


class MessageOut(BaseModel):
    role: str
    content: str
    timestamp: float | str | None = None


class SendIn(BaseModel):
    text: str = Field(min_length=1, max_length=8000)


class RunOut(BaseModel):
    run_id: str


@router.get("/sessions", response_model=list[ChatOut])
def list_chats(room: MemberTenant, user: CurrentUser, db: DB):
    return db.scalars(
        select(ChatSession)
        .where(ChatSession.tenant_id == room.id, ChatSession.user_id == user.id)
        .order_by(ChatSession.created_at.desc(), ChatSession.id.desc())
    ).all()


@router.post("/sessions", response_model=ChatOut, status_code=201)
def new_chat(room: MemberTenant, user: CurrentUser, db: DB, hermes: RoomHermes):
    chat = ChatSession(
        tenant_id=room.id, user_id=user.id, hermes_session_id=hermes.create_session(), title=""
    )
    db.add(chat)
    db.commit()
    db.refresh(chat)  # created_at is filled in by the database
    return chat


@router.get("/sessions/{chat_id}/messages", response_model=list[MessageOut])
def chat_messages(chat_id: int, room: MemberTenant, user: CurrentUser, db: DB, hermes: RoomHermes):
    chat = own_chat(db, room, user, chat_id)
    # only what a person would read: no tool calls, tool output or empty steps in between
    return [
        m
        for m in hermes.messages(chat.hermes_session_id)
        if m.get("role") in ("user", "assistant")
        and isinstance(m.get("content"), str)
        and m["content"].strip()
    ]


@router.post("/sessions/{chat_id}/messages", response_model=RunOut, status_code=202)
def send_message(
    chat_id: int, body: SendIn, room: MemberTenant, user: CurrentUser, db: DB, hermes: RoomHermes
):
    chat = own_chat(db, room, user, chat_id)
    run_id = hermes.start_run(chat.hermes_session_id, body.text)
    db.add(ChatRun(run_id=run_id, chat_session_id=chat.id))
    if not chat.title:
        chat.title = body.text.strip()[:TITLE_LENGTH]
    db.commit()
    return {"run_id": run_id}


@router.get("/runs/{run_id}/events")
def run_events(run_id: str, room: MemberTenant, user: CurrentUser, db: DB, hermes: RoomHermes):
    own_run(db, room, user, run_id)
    return StreamingResponse(
        hermes.open_events(run_id), media_type="text/event-stream", headers=SSE_HEADERS
    )
