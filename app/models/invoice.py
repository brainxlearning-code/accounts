import enum
from datetime import date, datetime, timezone
from typing import List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class InvoiceStatus(str, enum.Enum):
    draft = "draft"
    sent = "sent"
    partial = "partial"
    paid = "paid"
    void = "void"


class InvoiceLine(BaseModel):
    description: str = ""
    quantity: float = 1
    unit_price_minor: int = 0
    tax_rate: float = 0  # percent, e.g. 18

    def amount_minor(self) -> int:
        return round(self.quantity * self.unit_price_minor)

    def tax_amount_minor(self) -> int:
        return round(self.amount_minor() * self.tax_rate / 100)


class InvoiceCreate(BaseModel):
    customer_id: str
    issue_date: Optional[str] = None  # ISO date
    due_date: Optional[str] = None
    lines: List[InvoiceLine] = Field(min_length=1)
    notes: Optional[str] = None
    attachment_url: Optional[str] = None  # uploaded source PDF, if any


class InvoiceUpdate(BaseModel):
    customer_id: Optional[str] = None
    issue_date: Optional[str] = None
    due_date: Optional[str] = None
    lines: Optional[List[InvoiceLine]] = None
    notes: Optional[str] = None
    attachment_url: Optional[str] = None


class Invoice(BaseModel):
    id: str
    business_id: str
    number: str
    customer_id: str
    issue_date: str
    due_date: Optional[str] = None
    currency: str
    lines: List[InvoiceLine]
    subtotal_minor: int
    tax_minor: int
    total_minor: int
    amount_paid_minor: int = 0
    status: InvoiceStatus = InvoiceStatus.draft
    notes: Optional[str] = None
    attachment_url: Optional[str] = None
    journal_entry_id: Optional[str] = None
    created_at: str


def compute_totals(lines: List[InvoiceLine]) -> dict:
    subtotal = sum(l.amount_minor() for l in lines)
    tax = sum(l.tax_amount_minor() for l in lines)
    return {"subtotal_minor": subtotal, "tax_minor": tax, "total_minor": subtotal + tax}


def format_number(seq: int) -> str:
    return f"INV-{seq:04d}"


def new_invoice_record(
    data: InvoiceCreate, business_id: str, number: str, currency: str
) -> dict:
    totals = compute_totals(data.lines)
    today = date.today().isoformat()
    return {
        "id": str(uuid4()),
        "business_id": business_id,
        "number": number,
        "customer_id": data.customer_id,
        "issue_date": data.issue_date or today,
        "due_date": data.due_date,
        "currency": currency,
        "lines": [l.model_dump() for l in data.lines],
        **totals,
        "amount_paid_minor": 0,
        "status": InvoiceStatus.draft.value,
        "notes": data.notes,
        "attachment_url": data.attachment_url,
        "journal_entry_id": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def recompute_on_update(record: dict, data: InvoiceUpdate) -> dict:
    """Build the changed fields for a draft invoice edit, recomputing totals."""
    changes = data.model_dump(exclude_unset=True)
    if "lines" in changes and changes["lines"] is not None:
        lines = [InvoiceLine(**l) for l in changes["lines"]]
        changes["lines"] = [l.model_dump() for l in lines]
        changes.update(compute_totals(lines))
    return changes
