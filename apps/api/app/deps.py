"""FastAPI dependencies shared by the routes (F-04).

- get_db: one database session per request
- current_user: the logged-in user, or 401
- member_tenant: the room in the URL, or 403 when the user is not in it or it does not exist
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import SESSION_COOKIE, user_for_token
from app.models import Membership, Tenant, User


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as db:
        yield db


DB = Annotated[Session, Depends(get_db)]
SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def current_user(db: DB, token: SessionToken = None) -> User:
    user = user_for_token(db, token)
    if user is None:
        raise HTTPException(status_code=401, detail="Not logged in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def member_tenant(tenant: str, user: CurrentUser, db: DB) -> Tenant:
    # one query: the room must exist AND the user must be in it; both failures look the same
    room = db.scalar(
        select(Tenant)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .where(Tenant.slug == tenant, Membership.user_id == user.id)
    )
    if room is None:
        raise HTTPException(status_code=403, detail="No access to this room")
    return room


MemberTenant = Annotated[Tenant, Depends(member_tenant)]
