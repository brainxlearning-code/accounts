"""Bank-statement description parser (rule-based, no NLP).

Turns messy bank narration into {kind, vendor, method, reference} so the expense
importer can show a clean preview. Tuned against RAKBANK (UAE) statements but the
patterns are generic; add cases as new bank formats appear.

Only the confident case — bank fees/charges — gets a suggested category. Card
purchases and transfers are deliberately left uncategorized for the user to assign
(a learning layer will pre-fill these in a later pass).
"""

from __future__ import annotations

import re

# Bank charges/fees → always Bank Charges (6500). Matched as case-insensitive substrings.
_FEE_MARKERS = (
    "CHARGES INCL VAT",
    "WDL CHG",
    "FOREIGN TRANSACTION FEE",
    "RELATIONSHIP FEE",
)

_CARD_RE = re.compile(r"^PUR\s+\d{2}/\d{2}\s+(?P<body>.+?)(?:\s+\d{4})?$", re.IGNORECASE)
# Strip a leading foreign-amount prefix like "16.2 EUR " or "25.0 USD ".
_FX_PREFIX_RE = re.compile(r"^\d+(?:\.\d+)?\s+[A-Z]{3}\s+", re.IGNORECASE)
_TRF_OUT_RE = re.compile(r"TRF OUT TO\s+(?P<name>.+?)\s*$", re.IGNORECASE)

BANK_CHARGES_CODE = "6500"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _vendor_key(vendor: str) -> str:
    """Normalized grouping key for a vendor (used later for learned categorization)."""
    return re.sub(r"[^A-Z0-9]+", " ", (vendor or "").upper()).strip()


def parse_description(description: str) -> dict:
    """Return {kind, vendor, method, reference, suggested_code} for one narration."""
    desc = _clean(description)
    upper = desc.upper()

    # 1) Outgoing transfer to a person/company — vendor is the payee.
    m = _TRF_OUT_RE.search(desc)
    if m:
        vendor = _clean(m.group("name"))
        return _row("transfer_out", vendor, "Bank Transfer", None)

    # 2) Bank fees / charges — the one case we auto-categorize.
    if any(marker in upper for marker in _FEE_MARKERS):
        return _row("bank_fee", "Bank charge", None, BANK_CHARGES_CODE)

    # 3) ATM cash withdrawal.
    if upper.startswith("ATM WDL"):
        return _row("atm", "ATM withdrawal", "ATM", None)

    # 4) Card POS purchase: "PUR DD/MM <merchant> <last4>".
    m = _CARD_RE.match(desc)
    if m:
        body = _FX_PREFIX_RE.sub("", _clean(m.group("body")))
        return _row("card", _clean(body), "Card", None)

    # 5) Anything else — keep the raw narration as the vendor.
    return _row("other", desc, None, None)


def _row(kind: str, vendor: str, method, suggested_code) -> dict:
    return {
        "kind": kind,
        "vendor": vendor,
        "vendor_key": _vendor_key(vendor),
        "method": method,
        "reference": None,
        "suggested_code": suggested_code,
    }
