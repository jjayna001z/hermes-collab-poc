"""/me: things that belong to the logged-in user (F-04)."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.deps import DB, CurrentUser
from app.models import Membership, Tenant

router = APIRouter(prefix="/me", tags=["me"])


class TenantOut(BaseModel):
    """What the browser may know about a room: never hermes_url or the key."""

    model_config = ConfigDict(from_attributes=True)

    slug: str
    name: str


@router.get("/tenants", response_model=list[TenantOut])
def my_tenants(user: CurrentUser, db: DB):
    return db.scalars(
        select(Tenant)
        .join(Membership, Membership.tenant_id == Tenant.id)
        .where(Membership.user_id == user.id)
        .order_by(Tenant.slug)
    ).all()
