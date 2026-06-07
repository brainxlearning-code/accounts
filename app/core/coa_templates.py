"""Default Chart of Accounts templates.

`build_default_accounts(country, business_type)` returns an ordered list of account
dicts: {code, name, type, parent_code?, tags?}. The caller assigns ids and resolves
parent_code -> parent_id when inserting.

Conventional code ranges:
  1000s Assets · 2000s Liabilities · 3000s Equity · 4000s Income · 5000s COGS · 6000s Expenses
"""

from __future__ import annotations

# Common accounts shared by every template.
_STANDARD: list[dict] = [
    # Assets
    {"code": "1000", "name": "Cash", "type": "asset"},
    {"code": "1010", "name": "Bank Account", "type": "asset"},
    {"code": "1100", "name": "Accounts Receivable", "type": "asset"},
    {"code": "1200", "name": "Inventory", "type": "asset"},
    {"code": "1500", "name": "Fixed Assets", "type": "asset"},
    # Liabilities
    {"code": "2000", "name": "Accounts Payable", "type": "liability"},
    {"code": "2100", "name": "Taxes Payable", "type": "liability"},  # parent for tax sub-accounts
    {"code": "2200", "name": "Loans Payable", "type": "liability"},
    # Equity
    {"code": "3000", "name": "Owner's Capital", "type": "equity"},
    {"code": "3100", "name": "Owner's Drawings", "type": "equity"},
    {"code": "3200", "name": "Retained Earnings", "type": "equity"},
    # Income
    {"code": "4000", "name": "Sales Revenue", "type": "income"},
    {"code": "4100", "name": "Other Income", "type": "income"},
    # COGS
    {"code": "5000", "name": "Cost of Goods Sold", "type": "cogs"},
    # Expenses
    {"code": "6000", "name": "Rent", "type": "expense", "tags": ["tax-deductible"]},
    {"code": "6100", "name": "Salaries & Wages", "type": "expense", "tags": ["tax-deductible"]},
    {"code": "6200", "name": "Utilities", "type": "expense", "tags": ["tax-deductible", "recurring"]},
    {"code": "6300", "name": "Office Supplies", "type": "expense", "tags": ["tax-deductible"]},
    {"code": "6400", "name": "Marketing", "type": "expense", "tags": ["tax-deductible"]},
    {"code": "6500", "name": "Bank Charges", "type": "expense"},
    {"code": "6600", "name": "Payment Processing Fees", "type": "expense", "tags": ["tax-deductible"]},
]


def _tax_accounts(country: str | None) -> list[dict]:
    """Country-specific tax accounts (payable sub-account + input credit asset)."""
    c = (country or "").upper()
    if c == "IN":
        return [
            {"code": "2110", "name": "GST Payable", "type": "liability", "parent_code": "2100"},
            {"code": "1300", "name": "GST Input Credit", "type": "asset"},
        ]
    if c in ("AE", "SA"):
        return [
            {"code": "2110", "name": "VAT Payable", "type": "liability", "parent_code": "2100"},
            {"code": "1300", "name": "VAT Input", "type": "asset"},
        ]
    if c == "GB":
        return [
            {"code": "2110", "name": "VAT Payable", "type": "liability", "parent_code": "2100"},
            {"code": "1300", "name": "VAT Reclaimable", "type": "asset"},
        ]
    if c == "US":
        return [
            {"code": "2110", "name": "Sales Tax Payable", "type": "liability", "parent_code": "2100"},
        ]
    return [
        {"code": "2110", "name": "Tax Payable", "type": "liability", "parent_code": "2100"},
    ]


def build_default_accounts(country: str | None = None, business_type: str | None = None) -> list[dict]:
    accounts = [dict(a) for a in _STANDARD]
    accounts.extend(_tax_accounts(country))
    # Stable order by code so parents are inserted before children where codes sort naturally.
    accounts.sort(key=lambda a: a["code"])
    return accounts
