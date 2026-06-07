"""Sales ingestion core — provider-agnostic.

Takes already-normalized transactions (from the Nomod adapter, and later CSV/webhooks)
and, for each new one:
  1. de-duplicates on (business_id, external_id) — safe to re-run any time,
  2. posts a balanced cash-sale journal entry to the ledger,
  3. stores a `SalePayment` record linked to that entry.

A Nomod sale is collected money, so it books like the mirror of an expense:

    Dr Bank (net)  +  Dr Processing Fees (fee)
      Cr Sales Revenue (subtotal)  +  Cr Tax Payable (tax)

where net = gross - fee and subtotal = gross - tax, so debits == credits == gross.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException

from app.deps import payments_repo
from app.models.journal import JournalEntryCreate, JournalLine
from app.services import ledger

# Transactions in these states never post to the books.
_SKIP_STATUSES = {"failed", "voided", "canceled", "cancelled"}


def _resolve(business_id: str, code: str, label: str) -> str:
    acc = ledger.resolve_account(business_id, code)
    if not acc:
        raise HTTPException(
            status_code=400,
            detail=f"Missing account {code} ({label}). Set up the chart of accounts first.",
        )
    return acc["id"]


def _post_cash_sale(conn: dict, norm: dict) -> dict:
    bid = conn["business_id"]
    gross = norm["gross_minor"]
    fee = norm.get("fee_minor", 0)
    tax = norm.get("tax_minor", 0)
    net = norm.get("net_minor", gross - fee)
    subtotal = gross - tax

    lines = [
        JournalLine(account_id=_resolve(bid, conn["bank_account_code"], "Bank"), debit_minor=net),
    ]
    if fee > 0:
        lines.append(
            JournalLine(account_id=_resolve(bid, conn["fee_account_code"], "Processing Fees"), debit_minor=fee)
        )
    if subtotal > 0:
        lines.append(
            JournalLine(account_id=_resolve(bid, conn["revenue_account_code"], "Sales Revenue"), credit_minor=subtotal)
        )
    if tax > 0:
        lines.append(
            JournalLine(account_id=_resolve(bid, conn["tax_account_code"], "Tax Payable"), credit_minor=tax)
        )

    return ledger.post_entry(
        bid,
        JournalEntryCreate(
            date=norm.get("occurred_at"),
            memo=f"Nomod sale {norm['external_id']}",
            source="nomod",
            source_id=norm["external_id"],
            meta={
                "method": norm.get("method"),
                "fee_minor": fee,
                "customer_ref": norm.get("customer_ref"),
            },
            lines=lines,
        ),
    )


def ingest(conn: dict, normalized: list[dict]) -> dict:
    """Ingest a batch of normalized transactions. Idempotent on external_id."""
    bid = conn["business_id"]
    existing = {
        p["external_id"]
        for p in payments_repo.filter(
            lambda p: p["business_id"] == bid and p.get("source") == "nomod"
        )
    }
    created = 0
    skipped = 0
    failed: list[dict] = []

    for norm in normalized:
        ext = norm.get("external_id")
        if not ext or ext in existing:
            skipped += 1
            continue
        if norm.get("status") in _SKIP_STATUSES or norm.get("gross_minor", 0) <= 0:
            skipped += 1
            continue
        try:
            entry = _post_cash_sale(conn, norm)
        except HTTPException:
            raise  # missing accounts is a setup error — surface it, stop the batch
        except Exception as e:  # noqa: BLE001 — one bad row shouldn't fail the rest
            failed.append({"external_id": ext, "error": str(e)})
            continue

        payments_repo.add(
            {
                "id": str(uuid4()),
                "business_id": bid,
                "source": "nomod",
                "external_id": ext,
                "gross_minor": norm["gross_minor"],
                "fee_minor": norm.get("fee_minor", 0),
                "tax_minor": norm.get("tax_minor", 0),
                "net_minor": norm.get("net_minor", norm["gross_minor"] - norm.get("fee_minor", 0)),
                "currency": norm.get("currency", "USD"),
                "status": norm.get("status", "succeeded"),
                "method": norm.get("method"),
                "customer_ref": norm.get("customer_ref"),
                "occurred_at": norm.get("occurred_at") or datetime.now(timezone.utc).isoformat(),
                "journal_entry_id": entry["id"],
                "invoice_id": None,
                "raw": norm.get("raw"),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        existing.add(ext)
        created += 1

    return {"created": created, "skipped": skipped, "failed": failed}
