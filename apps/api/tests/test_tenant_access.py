"""Only members get into a room (F-04 AC3, AC4, AC5).

test_every_tenant_route_is_guarded walks every route of the app that has {tenant} in its path,
so endpoints added in later features are covered without writing new tests.
"""

import pytest
from fastapi.routing import iter_route_contexts
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import Membership, Tenant, User


def tenant_routes() -> list[tuple[str, str]]:
    """(method, path) of every route with {tenant}, read from the real app."""
    app = create_app("postgresql+psycopg://unused@localhost/unused")  # no connection is made
    # app.routes keeps included routers folded up; iter_route_contexts unfolds them with full paths
    found = [
        (method, route.path)
        for route in iter_route_contexts(app.routes)
        if "{tenant}" in (route.path or "")
        for method in sorted((route.methods or set()) - {"HEAD", "OPTIONS"})
    ]
    assert found, "expected at least one route under /tenants/{tenant}"
    return found


TENANT_ROUTES = tenant_routes()


def call(client, method: str, path: str, room: str):
    # placeholders other than {tenant} get a dummy value; the check must fail before they matter
    url = path.replace("{tenant}", room)
    url = "/".join("1" if part.startswith("{") else part for part in url.split("/"))
    return client.request(method, url, json={} if method != "GET" else None)


def test_my_tenants_lists_only_my_rooms(client, login):
    login("somchai")
    assert client.get("/me/tenants").json() == [{"slug": "dev", "name": "ห้อง Dev"}]


def test_admin_flag_does_not_open_rooms(client, login):
    login("sysadmin")
    assert client.get("/me/tenants").json() == []
    assert client.get("/tenants/dev").status_code == 403


def test_my_tenants_needs_a_login(client):
    assert client.get("/me/tenants").status_code == 401


def test_room_info_never_includes_the_hermes_key(client, login):
    login("somchai")
    assert client.get("/tenants/dev").json() == {"slug": "dev", "name": "ห้อง Dev"}


@pytest.mark.parametrize(("method", "path"), TENANT_ROUTES)
def test_every_tenant_route_is_guarded(client, login, method, path):
    # not logged in: 401 for any room
    assert call(client, method, path, "dev").status_code == 401
    login("somchai")
    # rooms somchai is not in, and a room that does not exist, look the same: 403
    for room in ("admin", "owner", "no-such-room"):
        r = call(client, method, path, room)
        assert r.status_code == 403, (method, path, room)
        assert r.json() == {"detail": "No access to this room"}
    # his own room gets through the check
    assert call(client, method, path, "dev").status_code not in (401, 403)


def test_removing_membership_takes_effect_at_once(client, login, seeded_url):
    login("somchai")
    assert client.get("/tenants/dev").status_code == 200
    engine = create_engine(seeded_url)
    with Session(engine) as db:
        user_id = db.scalar(select(User.id).where(User.username == "somchai"))
        tenant_id = db.scalar(select(Tenant.id).where(Tenant.slug == "dev"))
        db.execute(
            delete(Membership).where(
                Membership.user_id == user_id, Membership.tenant_id == tenant_id
            )
        )
        db.commit()
    engine.dispose()
    assert client.get("/tenants/dev").status_code == 403
    assert client.get("/me/tenants").json() == []
