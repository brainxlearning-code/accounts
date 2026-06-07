"""Invoice ↔ ledger posting. Translates invoice lifecycle into journal entries."""

from __future__ import annotations

from fastapi import HTTPException

from app.deps import invoices_repo
from app.models.journal import JournalEntryCreate, JournalLine
from app.services import ledger

# Account codes from the default Chart of Accounts (coa_templates.py).
AR_CODE = "1100"  # Accounts Receivable
REVENUE_CODE = "4000"  # Sales Revenue
TAX_PAYABLE_CODE = "2110"  # GST/VAT/Sales Tax Payable
DEFAULT_CASH_CODE = "1010"  # Bank Account


def _account_id(business_id: str, code: str, label: str) -> str:
    acc = ledger.resolve_account(business_id, code)
    if not acc:
        raise HTTPException(
            status_code=400,
            detail=f"Missing account {code} ({label}). Set up the chart of accounts first.",
        )
    return acc["id"]


def post_invoice_issue(invoice: dict) -> dict:
    """Dr A/R total; Cr Revenue subtotal; Cr Tax Payable tax. Marks invoice sent."""
    bid = invoice["business_id"]
    lines = [
        JournalLine(account_id=_account_id(bid, AR_CODE, "Accounts Receivable"), debit_minor=invoice["total_minor"]),
        JournalLine(account_id=_account_id(bid, REVENUE_CODE, "Sales Revenue"), credit_minor=invoice["subtotal_minor"]),
    ]
    if invoice["tax_minor"]:
        lines.append(
            JournalLine(account_id=_account_id(bid, TAX_PAYABLE_CODE, "Tax Payable"), credit_minor=invoice["tax_minor"])
        )
    entry = ledger.post_entry(
        bid,
        JournalEntryCreate(
            memo=f"Invoice {invoice['number']}",
            source="invoice",
            source_id=invoice["id"],
            lines=lines,
        ),
    )
    return invoices_repo.update(
        invoice["id"], {"status": "sent", "journal_entry_id": entry["id"]}
    )


def record_payment(invoice: dict, amount_minor: int, account_code: str = DEFAULT_CASH_CODE) -> dict:
    """Dr Cash/Bank; Cr A/R. Updates amount paid and status."""
    if invoice["status"] not in ("sent", "partial"):
        raise HTTPException(status_code=400, detail="Only sent/partial invoices can take payments")
    if amount_minor <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be positive")
    outstanding = invoice["total_minor"] - invoice.get("amount_paid_minor", 0)
    if amount_minor > outstanding:
        raise HTTPException(status_code=400, detail="Payment exceeds outstanding balance")

    bid = invoice["business_id"]
    ledger.post_entry(
        bid,
        JournalEntryCreate(
            memo=f"Payment for {invoice['number']}",
            source="payment",
            source_id=invoice["id"],
            lines=[
                JournalLine(account_id=_account_id(bid, account_code, "Cash/Bank"), debit_minor=amount_minor),
                JournalLine(account_id=_account_id(bid, AR_CODE, "Accounts Receivable"), credit_minor=amount_minor),
            ],
        ),
    )
    paid = invoice.get("amount_paid_minor", 0) + amount_minor
    status = "paid" if paid >= invoice["total_minor"] else "partial"
    return invoices_repo.update(invoice["id"], {"amount_paid_minor": paid, "status": status})


def void_invoice(invoice: dict) -> dict:
    """Reverse the issuing entry (if any) and mark void."""
    if invoice["status"] == "paid":
        raise HTTPException(status_code=400, detail="Cannot void a fully paid invoice")
    bid = invoice["business_id"]
    if invoice.get("journal_entry_id"):
        # Reverse the original issue entry: swap debits/credits.
        lines = [
            JournalLine(account_id=_account_id(bid, AR_CODE, "Accounts Receivable"), credit_minor=invoice["total_minor"]),
            JournalLine(account_id=_account_id(bid, REVENUE_CODE, "Sales Revenue"), debit_minor=invoice["subtotal_minor"]),
        ]
        if invoice["tax_minor"]:
            lines.append(
                JournalLine(account_id=_account_id(bid, TAX_PAYABLE_CODE, "Tax Payable"), debit_minor=invoice["tax_minor"])
            )
        ledger.post_entry(
            bid,
            JournalEntryCreate(
                memo=f"Void invoice {invoice['number']}",
                source="void",
                source_id=invoice["id"],
                lines=lines,
            ),
        )
    return invoices_repo.update(invoice["id"], {"status": "void"})
