"""/tenants/{tenant}: everything inside one room (F-04).

The membership check is attached to the whole router, so every endpoint added here later
(chat in F-05, approvals in F-06) is checked without having to remember it.
Never add a route with {tenant} anywhere else: apps/api/tests/test_tenant_access.py checks them.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.deps import MemberTenant, member_tenant
from app.routes import chat
from app.routes.me import TenantOut

router = APIRouter(
    prefix="/tenants/{tenant}", tags=["tenants"], dependencies=[Depends(member_tenant)]
)


@router.get("", response_model=TenantOut)
def get_tenant(room: MemberTenant):
    return room


# chat endpoints (F-05) sit under /tenants/{tenant} and inherit the membership check
router.include_router(chat.router)
