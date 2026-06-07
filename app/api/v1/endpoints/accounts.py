from fastapi import APIRouter, Depends, HTTPException

from app.deps import (
    accounts_repo,
    businesses_repo,
    get_current_user,
    require_account_editor,
    require_membership,
)
from app.models.account import (
    Account,
    AccountCreate,
    AccountUpdate,
    apply_update,
    new_account_record,
    to_read,
)
from app.services.coa_service import seed_default_coa

# Mounted at /businesses/{business_id}/accounts
router = APIRouter(prefix="/businesses/{business_id}/accounts", tags=["accounts"])


def _business_accounts(business_id: str) -> list[dict]:
    return accounts_repo.filter(lambda a: a["business_id"] == business_id)


@router.get("", response_model=list[Account])
def list_accounts(
    business_id: str,
    include_inactive: bool = False,
    current_user: dict = Depends(get_current_user),
) -> list[Account]:
    require_membership(business_id, current_user["id"])
    rows = _business_accounts(business_id)
    if not include_inactive:
        rows = [a for a in rows if a.get("is_active", True)]
    rows.sort(key=lambda a: a.get("code", ""))
    # Live balances from the ledger (opening balance + posted journal activity).
    from app.services import ledger

    balances = ledger.account_balances(business_id)
    return [
        Account(**a, balance_minor=balances.get(a["id"], a.get("opening_balance_minor", 0)))
        for a in rows
    ]


@router.post("", response_model=Account, status_code=201)
def create_account(
    business_id: str,
    data: AccountCreate,
    current_user: dict = Depends(get_current_user),
) -> Account:
    require_account_editor(business_id, current_user["id"])
    # Unique code per business.
    if accounts_repo.find(
        lambda a: a["business_id"] == business_id and a["code"] == data.code
    ):
        raise HTTPException(status_code=409, detail=f"Account code {data.code} already exists")
    # Parent must belong to the same business.
    if data.parent_id:
        parent = accounts_repo.get(data.parent_id)
        if not parent or parent["business_id"] != business_id:
            raise HTTPException(status_code=400, detail="Invalid parent account")
    record = new_account_record(data, business_id)
    accounts_repo.add(record)
    return to_read(record)


@router.patch("/{account_id}", response_model=Account)
def update_account(
    business_id: str,
    account_id: str,
    data: AccountUpdate,
    current_user: dict = Depends(get_current_user),
) -> Account:
    require_account_editor(business_id, current_user["id"])
    account = accounts_repo.get(account_id)
    if not account or account["business_id"] != business_id:
        raise HTTPException(status_code=404, detail="Account not found")
    changes = apply_update(data)
    # Guard against self-parenting and cross-business parents.
    if changes.get("parent_id"):
        if changes["parent_id"] == account_id:
            raise HTTPException(status_code=400, detail="An account cannot be its own parent")
        parent = accounts_repo.get(changes["parent_id"])
        if not parent or parent["business_id"] != business_id:
            raise HTTPException(status_code=400, detail="Invalid parent account")
    if "code" in changes:
        clash = accounts_repo.find(
            lambda a: a["business_id"] == business_id
            and a["code"] == changes["code"]
            and a["id"] != account_id
        )
        if clash:
            raise HTTPException(status_code=409, detail="Account code already exists")
    if changes:
        account = accounts_repo.update(account_id, changes)
    return to_read(account)


@router.delete("/{account_id}", status_code=204)
def delete_account(
    business_id: str,
    account_id: str,
    current_user: dict = Depends(get_current_user),
) -> None:
    require_account_editor(business_id, current_user["id"])
    account = accounts_repo.get(account_id)
    if not account or account["business_id"] != business_id:
        raise HTTPException(status_code=404, detail="Account not found")
    has_children = accounts_repo.find(lambda a: a.get("parent_id") == account_id)
    if has_children:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete an account that has sub-accounts. Delete or reparent them first.",
        )
    accounts_repo.delete(account_id)
    return None


@router.post("/seed-defaults", response_model=list[Account])
def seed_defaults(
    business_id: str, current_user: dict = Depends(get_current_user)
) -> list[Account]:
    require_account_editor(business_id, current_user["id"])
    business = businesses_repo.get(business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    seed_default_coa(
        business_id, business.get("country"), business.get("business_type")
    )
    rows = sorted(_business_accounts(business_id), key=lambda a: a.get("code", ""))
    return [to_read(a) for a in rows]
