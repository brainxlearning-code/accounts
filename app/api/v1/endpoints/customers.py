from fastapi import APIRouter, Depends, HTTPException

from app.deps import (
    customers_repo,
    get_current_user,
    require_account_editor,
    require_membership,
)
from app.models.customer import (
    Customer,
    CustomerCreate,
    CustomerUpdate,
    apply_update,
    new_customer_record,
)

router = APIRouter(prefix="/businesses/{business_id}/customers", tags=["customers"])


@router.get("", response_model=list[Customer])
def list_customers(business_id: str, current_user: dict = Depends(get_current_user)):
    require_membership(business_id, current_user["id"])
    rows = customers_repo.filter(lambda c: c["business_id"] == business_id)
    rows.sort(key=lambda c: c.get("name", "").lower())
    return rows


@router.post("", response_model=Customer, status_code=201)
def create_customer(
    business_id: str, data: CustomerCreate, current_user: dict = Depends(get_current_user)
):
    require_account_editor(business_id, current_user["id"])
    record = new_customer_record(data, business_id)
    customers_repo.add(record)
    return record


@router.patch("/{customer_id}", response_model=Customer)
def update_customer(
    business_id: str,
    customer_id: str,
    data: CustomerUpdate,
    current_user: dict = Depends(get_current_user),
):
    require_account_editor(business_id, current_user["id"])
    c = customers_repo.get(customer_id)
    if not c or c["business_id"] != business_id:
        raise HTTPException(status_code=404, detail="Customer not found")
    changes = apply_update(data)
    if changes:
        c = customers_repo.update(customer_id, changes)
    return c
