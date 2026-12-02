"""/auth: log in, log out and who am I (F-04)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth import SESSION_COOKIE, SESSION_LIFETIME, authenticate, end_session, start_session
from app.deps import DB, CurrentUser, SessionToken

router = APIRouter(prefix="/auth", tags=["auth"])

# the same options when setting and when deleting, or the browser keeps the old cookie
COOKIE_OPTIONS = {"path": "/", "httponly": True, "secure": True, "samesite": "lax"}


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    display_name: str
    is_admin: bool


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, response: Response, db: DB):
    user = authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = start_session(db, user)
    max_age = int(SESSION_LIFETIME.total_seconds())
    response.set_cookie(SESSION_COOKIE, token, max_age=max_age, **COOKIE_OPTIONS)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response, db: DB, token: SessionToken = None) -> None:
    if token:
        end_session(db, token)
    response.delete_cookie(SESSION_COOKIE, **COOKIE_OPTIONS)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
