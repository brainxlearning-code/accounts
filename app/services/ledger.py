"""The double-entry ledger: post balanced journal entries and read balances.

Account balances are derived (never stored): opening balance + the signed sum of all
posted journal lines, where the sign follows the account's normal side.
"""

from __future__ import annotations

from typing import Optional

from app.deps import accounts_repo, journal_repo
from app.models.journal import JournalEntryCreate, new_journal_record

# Debit-normal types increase with debits; credit-normal with credits.
DEBIT_NORMAL = {"asset", "expense", "cogs"}


def resolve_account(business_id: str, code: str) -> Optional[dict]:
    return accounts_repo.find(
        lambda a: a["business_id"] == business_id and a.get("code") == code
    )


def post_entry(business_id: str, data: JournalEntryCreate) -> dict:
    """Validate (via the model) and persist a balanced journal entry."""
    record = new_journal_record(data, business_id)
    journal_repo.add(record)
    return record


def _entries(business_id: str) -> list[dict]:
    return journal_repo.filter(lambda e: e["business_id"] == business_id)


def account_balances(business_id: str) -> dict[str, int]:
    """Return {account_id: balance_minor} = opening + signed posted activity."""
    accounts = accounts_repo.filter(lambda a: a["business_id"] == business_id)
    types = {a["id"]: a["type"] for a in accounts}
    balances: dict[str, int] = {
        a["id"]: a.get("opening_balance_minor", 0) for a in accounts
    }
    for entry in _entries(business_id):
        for line in entry.get("lines", []):
            aid = line["account_id"]
            if aid not in balances:
                continue
            delta = line.get("debit_minor", 0) - line.get("credit_minor", 0)
            if types.get(aid) not in DEBIT_NORMAL:
                delta = -delta  # credit-normal: credits increase the balance
            balances[aid] += delta
    return balances


def trial_balance(business_id: str) -> dict:
    """Per-account net debit/credit columns plus grand totals (which must match)."""
    accounts = sorted(
        accounts_repo.filter(lambda a: a["business_id"] == business_id),
        key=lambda a: a.get("code", ""),
    )
    balances = account_balances(business_id)
    rows = []
    total_debit = 0
    total_credit = 0
    for a in accounts:
        natural = balances.get(a["id"], 0)  # signed in the account's normal direction
        # Convert to a raw debit/credit presentation.
        if a["type"] in DEBIT_NORMAL:
            debit, credit = (natural, 0) if natural >= 0 else (0, -natural)
        else:
            debit, credit = (0, natural) if natural >= 0 else (-natural, 0)
        if debit == 0 and credit == 0:
            continue
        total_debit += debit
        total_credit += credit
        rows.append(
            {
                "account_id": a["id"],
                "code": a["code"],
                "name": a["name"],
                "type": a["type"],
                "debit_minor": debit,
                "credit_minor": credit,
            }
        )
    return {
        "rows": rows,
        "total_debit_minor": total_debit,
        "total_credit_minor": total_credit,
        "balanced": total_debit == total_credit,
    }
