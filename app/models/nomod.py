"""Nomod payment-gateway integration models.

A Nomod sale is *collected* money (card / payment link / Nomod invoice paid), so it
carries no receivable. It is stored as a `SalePayment` and posted to the ledger as a
cash sale (see `services/sales_ingest.py`).
"""

from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel


class NomodConnect(BaseModel):
    """Payload to connect or update a business's Nomod integration."""

    api_key: str
    bank_account_code: str = "1010"      # asset account Nomod settles into
    fee_account_code: str = "6600"       # expense account for Nomod's processing fee
    revenue_account_code: str = "4000"   # income account for the sale
    tax_account_code: str = "2110"       # tax payable
    api_base: Optional[str] = None       # override the Nomod API base URL if needed


class NomodConnection(BaseModel):
    """Public view of a connection — note `api_key` is intentionally NOT exposed."""

    id: str                              # == business_id (one connection per business)
    business_id: str
    bank_account_code: str
    fee_account_code: str
    revenue_account_code: str
    tax_account_code: str
    api_base: Optional[str] = None
    status: str = "connected"            # connected | error
    last_synced_at: Optional[str] = None
    last_error: Optional[str] = None
    cursor: Optional[str] = None         # last seen txn timestamp, for incremental pulls
    created_at: str


class SalePayment(BaseModel):
    id: str
    business_id: str
    source: str = "nomod"                # nomod | csv | webhook
    external_id: str                     # Nomod transaction id — idempotency key
    gross_minor: int
    fee_minor: int = 0
    tax_minor: int = 0
    net_minor: int
    currency: str
    status: str                          # succeeded | refunded | failed
    method: Optional[str] = None
    customer_ref: Optional[str] = None
    occurred_at: str
    journal_entry_id: Optional[str] = None
    invoice_id: Optional[str] = None     # set when reconciled to an existing invoice
    raw: Optional[dict] = None           # untouched provider payload, for audit
    created_at: str


def new_connection_record(
    data: NomodConnect, business_id: str, existing: Optional[dict] = None
) -> dict:
    """Build a connection record, preserving sync state across re-connects."""
    now = datetime.now(timezone.utc).isoformat()
    return {
        "id": business_id,
        "business_id": business_id,
        "api_key": data.api_key,
        "bank_account_code": data.bank_account_code,
        "fee_account_code": data.fee_account_code,
        "revenue_account_code": data.revenue_account_code,
        "tax_account_code": data.tax_account_code,
        "api_base": data.api_base,
        "status": "connected",
        "last_error": None,
        "last_synced_at": existing.get("last_synced_at") if existing else None,
        "cursor": existing.get("cursor") if existing else None,
        "created_at": existing.get("created_at") if existing else now,
    }
