from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.deps import (
    businesses_repo,
    get_current_user,
    memberships_repo,
    require_membership,
    require_owner,
    users_repo,
)
from app.models.business import (
    BusinessCreate,
    BusinessUpdate,
    BusinessWithRole,
    apply_update,
    new_business_record,
)
from app.models.membership import Role, new_membership_record
from app.services.coa_service import seed_default_coa

router = APIRouter()


@router.post("", response_model=BusinessWithRole, status_code=201)
def create_business(
    data: BusinessCreate, current_user: dict = Depends(get_current_user)
) -> BusinessWithRole:
    record = new_business_record(data, created_by=current_user["id"])
    businesses_repo.add(record)
    # Creator becomes the owner.
    memberships_repo.add(
        new_membership_record(current_user["id"], record["id"], Role.owner)
    )
    # Seed a default chart of accounts for the new business (country-aware).
    seed_default_coa(record["id"], record.get("country"), record.get("business_type"))
    return BusinessWithRole(**record, my_role=Role.owner.value)


@router.get("", response_model=list[BusinessWithRole])
def list_my_businesses(
    include_archived: bool = False,
    current_user: dict = Depends(get_current_user),
) -> list[BusinessWithRole]:
    my_memberships = memberships_repo.filter(
        lambda m: m["user_id"] == current_user["id"]
    )
    role_by_business = {m["business_id"]: m["role"] for m in my_memberships}
    result: list[BusinessWithRole] = []
    for biz in businesses_repo.list():
        role = role_by_business.get(biz["id"])
        if not role:
            continue
        if not include_archived and biz.get("status") == "archived":
            continue
        result.append(BusinessWithRole(**biz, my_role=role))
    return result


@router.get("/{business_id}", response_model=BusinessWithRole)
def get_business(
    business_id: str, current_user: dict = Depends(get_current_user)
) -> BusinessWithRole:
    membership = require_membership(business_id, current_user["id"])
    biz = businesses_repo.get(business_id)
    return BusinessWithRole(**biz, my_role=membership["role"])


@router.patch("/{business_id}", response_model=BusinessWithRole)
def update_business(
    business_id: str,
    data: BusinessUpdate,
    current_user: dict = Depends(get_current_user),
) -> BusinessWithRole:
    membership = require_owner(business_id, current_user["id"])
    biz = businesses_repo.get(business_id)
    changes = apply_update(biz, data)
    if changes:
        biz = businesses_repo.update(business_id, changes)
    return BusinessWithRole(**biz, my_role=membership["role"])


@router.post("/{business_id}/archive", response_model=BusinessWithRole)
def archive_business(
    business_id: str, current_user: dict = Depends(get_current_user)
) -> BusinessWithRole:
    membership = require_owner(business_id, current_user["id"])
    biz = businesses_repo.update(
        business_id,
        {"status": "archived", "archived_at": datetime.now(timezone.utc).isoformat()},
    )
    return BusinessWithRole(**biz, my_role=membership["role"])


@router.post("/{business_id}/restore", response_model=BusinessWithRole)
def restore_business(
    business_id: str, current_user: dict = Depends(get_current_user)
) -> BusinessWithRole:
    membership = require_owner(business_id, current_user["id"])
    biz = businesses_repo.update(
        business_id, {"status": "active", "archived_at": None}
    )
    return BusinessWithRole(**biz, my_role=membership["role"])


@router.get("/{business_id}/members")
def list_members(
    business_id: str, current_user: dict = Depends(get_current_user)
) -> list[dict]:
    require_membership(business_id, current_user["id"])
    members = memberships_repo.filter(lambda m: m["business_id"] == business_id)
    out: list[dict] = []
    for m in members:
        u = users_repo.get(m["user_id"])
        out.append(
            {
                "user_id": m["user_id"],
                "email": u["email"] if u else None,
                "full_name": u["full_name"] if u else None,
                "role": m["role"],
            }
        )
    return out
