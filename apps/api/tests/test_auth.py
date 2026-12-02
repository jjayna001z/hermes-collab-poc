"""Log in, log out and session expiry (F-04 AC1, AC2, AC5)."""

from datetime import timedelta

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from app.auth import SESSION_COOKIE, utcnow
from app.models import AuthSession
from app.security import hash_token


def test_login_returns_the_user_and_sets_a_safe_cookie(client, login):
    r = login("somchai")
    assert r.status_code == 200
    assert r.json() == {"username": "somchai", "display_name": "สมชาย (Dev)", "is_admin": False}
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    for flag in ("httponly", "secure", "samesite=lax", "path=/", "max-age=28800"):
        assert flag in cookie


def test_wrong_password_and_unknown_user_look_the_same(client, login):
    wrong_password = login("somchai", "not-the-password")
    unknown_user = login("nobody", "not-the-password")
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert (
        wrong_password.json() == unknown_user.json() == {"detail": "Invalid username or password"}
    )
    assert "set-cookie" not in wrong_password.headers


def test_only_the_hash_of_the_token_is_stored(client, login, seeded_url):
    login("somchai")
    token = client.cookies[SESSION_COOKIE]
    engine = create_engine(seeded_url)
    with Session(engine) as db:
        stored = db.scalars(select(AuthSession.token_hash)).all()
    engine.dispose()
    assert stored == [hash_token(token)]
    assert token not in stored


def test_me_needs_a_login(client, login):
    assert client.get("/auth/me").status_code == 401
    login("suda")
    assert client.get("/auth/me").json()["username"] == "suda"


def test_logout_makes_the_old_cookie_useless(client, login):
    login("somchai")
    token = client.cookies[SESSION_COOKIE]
    assert client.post("/auth/logout").status_code == 204
    # send the old token again on purpose, as a stolen cookie would be
    client.cookies.set(SESSION_COOKIE, token, domain="testserver.local")
    assert client.get("/auth/me").status_code == 401


def test_logout_without_a_session_is_fine(client):
    assert client.post("/auth/logout").status_code == 204


def test_expired_session_is_rejected(client, login, seeded_url):
    login("somchai")
    engine = create_engine(seeded_url)
    with Session(engine) as db:
        db.execute(update(AuthSession).values(expires_at=utcnow() - timedelta(seconds=1)))
        db.commit()
    engine.dispose()
    assert client.get("/auth/me").status_code == 401


def test_made_up_token_is_rejected(client):
    client.cookies.set(SESSION_COOKIE, "made-up-token", domain="testserver.local")
    assert client.get("/auth/me").status_code == 401
