from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.deps import (
    businesses_repo,
    customers_repo,
    get_current_user,
    invoices_repo,
    require_account_editor,
    require_membership,
)
from app.models.invoice import (
    Invoice,
    InvoiceCreate,
    InvoiceUpdate,
    format_number,
    new_invoice_record,
    recompute_on_update,
)
from app.services import invoice_service

router = APIRouter(prefix="/businesses/{business_id}/invoices", tags=["invoices"])


class PaymentRequest(BaseModel):
    amount_minor: int
    account_code: Optional[str] = None


def _get_owned(business_id: str, invoice_id: str) -> dict:
    inv = invoices_repo.get(invoice_id)
    if not inv or inv["business_id"] != business_id:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return inv


def _next_number(business_id: str) -> str:
    count = len(invoices_repo.filter(lambda i: i["business_id"] == business_id))
    return format_number(count + 1)


@router.get("", response_model=list[Invoice])
def list_invoices(
    business_id: str,
    status: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    require_membership(business_id, current_user["id"])
    rows = invoices_repo.filter(lambda i: i["business_id"] == business_id)
    if status:
        rows = [i for i in rows if i["status"] == status]
    rows.sort(key=lambda i: i.get("number", ""), reverse=True)
    return rows


@router.post("", response_model=Invoice, status_code=201)
def create_invoice(
    business_id: str, data: InvoiceCreate, current_user: dict = Depends(get_current_user)
):
    require_account_editor(business_id, current_user["id"])
    business = businesses_repo.get(business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    customer = customers_repo.get(data.customer_id)
    if not customer or customer["business_id"] != business_id:
        raise HTTPException(status_code=400, detail="Invalid customer")
    record = new_invoice_record(
        data, business_id, _next_number(business_id), business.get("currency", "USD")
    )
    invoices_repo.add(record)
    return record


@router.get("/{invoice_id}", response_model=Invoice)
def get_invoice(business_id: str, invoice_id: str, current_user: dict = Depends(get_current_user)):
    require_membership(business_id, current_user["id"])
    return _get_owned(business_id, invoice_id)


@router.patch("/{invoice_id}", response_model=Invoice)
def update_invoice(
    business_id: str,
    invoice_id: str,
    data: InvoiceUpdate,
    current_user: dict = Depends(get_current_user),
):
    require_account_editor(business_id, current_user["id"])
    inv = _get_owned(business_id, invoice_id)
    if inv["status"] != "draft":
        raise HTTPException(status_code=400, detail="Only draft invoices can be edited")
    changes = recompute_on_update(inv, data)
    if changes:
        inv = invoices_repo.update(invoice_id, changes)
    return inv


@router.post("/{invoice_id}/send", response_model=Invoice)
def send_invoice(business_id: str, invoice_id: str, current_user: dict = Depends(get_current_user)):
    require_account_editor(business_id, current_user["id"])
    inv = _get_owned(business_id, invoice_id)
    if inv["status"] != "draft":
        raise HTTPException(status_code=400, detail="Invoice already sent")
    return invoice_service.post_invoice_issue(inv)


@router.post("/{invoice_id}/payments", response_model=Invoice)
def add_payment(
    business_id: str,
    invoice_id: str,
    payment: PaymentRequest,
    current_user: dict = Depends(get_current_user),
):
    require_account_editor(business_id, current_user["id"])
    inv = _get_owned(business_id, invoice_id)
    return invoice_service.record_payment(
        inv, payment.amount_minor, payment.account_code or "1010"
    )


@router.post("/{invoice_id}/void", response_model=Invoice)
def void_invoice(business_id: str, invoice_id: str, current_user: dict = Depends(get_current_user)):
    require_account_editor(business_id, current_user["id"])
    inv = _get_owned(business_id, invoice_id)
    return invoice_service.void_invoice(inv)
