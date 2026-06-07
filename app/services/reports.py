"""Financial statements derived from the journal — P&L, Balance Sheet, Cash Flow.

All read-only; balances are computed from journal lines (never stored). Money is
integer minor units throughout. Dates filter on the entry's `date` (ISO), date-only.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from typing import Optional

from app.deps import accounts_repo, journal_repo

DEBIT_NORMAL = {"asset", "expense", "cogs"}
_CASH_RE = re.compile(r"cash|bank|wallet|petty", re.I)
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _entry_date(e: dict) -> str:
    return (e.get("date") or e.get("created_at") or "")[:10]


def _accounts(business_id: str) -> list[dict]:
    return accounts_repo.filter(lambda a: a["business_id"] == business_id)


def _entries(business_id: str) -> list[dict]:
    return journal_repo.filter(lambda e: e["business_id"] == business_id)


def _is_cash(a: dict) -> bool:
    if a.get("type") != "asset":
        return False
    tags = {str(t).lower() for t in (a.get("tags") or [])}
    return bool(tags & {"cash", "bank"}) or bool(_CASH_RE.search(a.get("name", "")))


# ── Profit & Loss (period) ────────────────────────────────────────────────────
def profit_loss(business_id: str, date_from: Optional[str] = None, date_to: Optional[str] = None) -> dict:
    accts = {a["id"]: a for a in _accounts(business_id)}
    net: dict[str, int] = defaultdict(int)  # account_id -> period net (natural, positive)

    for e in _entries(business_id):
        d = _entry_date(e)
        if date_from and d < date_from:
            continue
        if date_to and d > date_to:
            continue
        for line in e.get("lines", []):
            a = accts.get(line["account_id"])
            if not a or a["type"] not in ("income", "expense", "cogs"):
                continue
            debit = line.get("debit_minor", 0)
            credit = line.get("credit_minor", 0)
            # income is credit-normal; expense/cogs are debit-normal
            net[a["id"]] += (credit - debit) if a["type"] == "income" else (debit - credit)

    def section(types):
        rows = []
        for a in sorted(accts.values(), key=lambda x: x.get("code", "")):
            if a["type"] not in types:
                continue
            amt = net.get(a["id"], 0)
            if amt == 0:
                continue
            rows.append({"account_id": a["id"], "code": a["code"], "name": a["name"], "amount_minor": amt})
        return rows, sum(r["amount_minor"] for r in rows)

    income, total_income = section({"income"})
    cogs, total_cogs = section({"cogs"})
    expenses, total_expenses = section({"expense"})
    gross = total_income - total_cogs
    net_profit = gross - total_expenses
    return {
        "from": date_from,
        "to": date_to,
        "income": income,
        "total_income_minor": total_income,
        "cogs": cogs,
        "total_cogs_minor": total_cogs,
        "gross_profit_minor": gross,
        "expenses": expenses,
        "total_expenses_minor": total_expenses,
        "net_profit_minor": net_profit,
    }


# ── Balance Sheet (as-of) ─────────────────────────────────────────────────────
def balance_sheet(business_id: str, as_of: Optional[str] = None) -> dict:
    accts = {a["id"]: a for a in _accounts(business_id)}
    bal: dict[str, int] = {a["id"]: a.get("opening_balance_minor", 0) for a in accts.values()}
    earnings = 0  # net income up to as_of → "Current Year Earnings" under equity

    for e in _entries(business_id):
        if as_of and _entry_date(e) > as_of:
            continue
        for line in e.get("lines", []):
            a = accts.get(line["account_id"])
            if not a:
                continue
            debit = line.get("debit_minor", 0)
            credit = line.get("credit_minor", 0)
            natural = (debit - credit) if a["type"] in DEBIT_NORMAL else (credit - debit)
            if a["type"] in ("income", "expense", "cogs"):
                # not on the balance sheet — roll into retained earnings
                earnings += (credit - debit) if a["type"] == "income" else -(debit - credit)
            else:
                bal[a["id"]] += natural

    def section(t):
        rows = []
        for a in sorted(accts.values(), key=lambda x: x.get("code", "")):
            if a["type"] != t:
                continue
            amt = bal.get(a["id"], 0)
            if amt == 0:
                continue
            rows.append({"account_id": a["id"], "code": a["code"], "name": a["name"], "amount_minor": amt})
        return rows, sum(r["amount_minor"] for r in rows)

    assets, total_assets = section("asset")
    liabilities, total_liabilities = section("liability")
    equity, total_equity = section("equity")
    total_equity_with_earnings = total_equity + earnings
    return {
        "as_of": as_of,
        "assets": assets,
        "total_assets_minor": total_assets,
        "liabilities": liabilities,
        "total_liabilities_minor": total_liabilities,
        "equity": equity,
        "current_earnings_minor": earnings,
        "total_equity_minor": total_equity_with_earnings,
        "total_liabilities_and_equity_minor": total_liabilities + total_equity_with_earnings,
        "balanced": total_assets == total_liabilities + total_equity_with_earnings,
    }


# ── Cash Flow (period, simplified direct method) ──────────────────────────────
_CATEGORY = {
    "income": "operating", "expense": "operating", "cogs": "operating",
    "asset": "investing", "liability": "financing", "equity": "financing",
}


def cash_flow(business_id: str, date_from: Optional[str] = None, date_to: Optional[str] = None) -> dict:
    accts = {a["id"]: a for a in _accounts(business_id)}
    cash_ids = {a["id"] for a in accts.values() if _is_cash(a)}

    opening_cash = sum(
        a.get("opening_balance_minor", 0) for a in accts.values() if a["id"] in cash_ids
    )
    period_change = 0
    agg: dict[str, int] = defaultdict(int)  # counter_account_id -> cash impact (+ = inflow)

    for e in _entries(business_id):
        d = _entry_date(e)
        cash_delta = sum(
            l.get("debit_minor", 0) - l.get("credit_minor", 0)
            for l in e.get("lines", [])
            if l["account_id"] in cash_ids
        )
        if cash_delta == 0:
            continue
        before = bool(date_from) and d < date_from
        within = (not date_from or d >= date_from) and (not date_to or d <= date_to)
        if before:
            opening_cash += cash_delta
            continue
        if not within:
            continue
        period_change += cash_delta
        others = [l for l in e.get("lines", []) if l["account_id"] not in cash_ids]
        total_other = sum(abs(l.get("debit_minor", 0) - l.get("credit_minor", 0)) for l in others) or 1
        for l in others:
            share = abs(l.get("debit_minor", 0) - l.get("credit_minor", 0)) / total_other
            agg[l["account_id"]] += round(cash_delta * share)

    buckets: dict[str, list] = {"operating": [], "investing": [], "financing": []}
    for aid, amt in agg.items():
        a = accts.get(aid)
        if not a or amt == 0:
            continue
        cat = _CATEGORY.get(a["type"], "operating")
        buckets[cat].append({"account_id": aid, "code": a.get("code"), "name": a["name"], "amount_minor": amt})

    def total(cat):
        return sum(r["amount_minor"] for r in buckets[cat])

    return {
        "from": date_from,
        "to": date_to,
        "opening_cash_minor": opening_cash,
        "operating": buckets["operating"],
        "operating_total_minor": total("operating"),
        "investing": buckets["investing"],
        "investing_total_minor": total("investing"),
        "financing": buckets["financing"],
        "financing_total_minor": total("financing"),
        "net_change_minor": period_change,
        "closing_cash_minor": opening_cash + period_change,
        "has_cash_accounts": bool(cash_ids),
    }


# ── Dashboard (one business: KPIs + 12-month series + top cash movements) ──────
def _monthly12(entries: list, accts: dict) -> list:
    today = date.today()
    seq = []
    for i in range(11, -1, -1):
        mm, yy = today.month - i, today.year
        while mm <= 0:
            mm += 12
            yy -= 1
        seq.append(f"{yy:04d}-{mm:02d}")
    idx = {mk: i for i, mk in enumerate(seq)}
    rev = [0] * 12
    exp = [0] * 12
    for e in entries:
        i = idx.get(_entry_date(e)[:7])
        if i is None:
            continue
        for l in e.get("lines", []):
            a = accts.get(l["account_id"])
            if not a:
                continue
            d, c = l.get("debit_minor", 0), l.get("credit_minor", 0)
            if a["type"] == "income":
                rev[i] += c - d
            elif a["type"] in ("expense", "cogs"):
                exp[i] += d - c
    return [
        {"month": seq[i], "label": _MONTHS[int(seq[i][5:7]) - 1], "revenue_minor": rev[i], "expenses_minor": exp[i]}
        for i in range(12)
    ]


def _top_txns(entries: list, accts: dict, label: Optional[str] = None):
    inflows, outflows = [], []
    for e in entries:
        meta = e.get("meta") or {}
        d = _entry_date(e)
        for l in e.get("lines", []):
            a = accts.get(l["account_id"])
            if not a:
                continue
            debit, credit = l.get("debit_minor", 0), l.get("credit_minor", 0)
            if a["type"] == "income" and credit > 0:
                inflows.append({"name": meta.get("vendor") or a["name"], "sub": e.get("memo") or label or a["name"], "amount_minor": credit, "date": d})
            elif a["type"] in ("expense", "cogs") and debit > 0:
                outflows.append({"name": meta.get("vendor") or a["name"], "sub": e.get("memo") or label or a["name"], "amount_minor": debit, "date": d})
    inflows.sort(key=lambda x: x["amount_minor"], reverse=True)
    outflows.sort(key=lambda x: x["amount_minor"], reverse=True)
    return inflows[:5], outflows[:5]


def dashboard(business_id: str) -> dict:
    from app.services.ledger import account_balances

    accts_list = _accounts(business_id)
    accts = {a["id"]: a for a in accts_list}
    entries = _entries(business_id)
    balances = account_balances(business_id)

    revenue = expenses = 0
    for e in entries:
        for l in e.get("lines", []):
            a = accts.get(l["account_id"])
            if not a:
                continue
            d, c = l.get("debit_minor", 0), l.get("credit_minor", 0)
            if a["type"] == "income":
                revenue += c - d
            elif a["type"] in ("expense", "cogs"):
                expenses += d - c

    cash = sum(balances.get(a["id"], 0) for a in accts_list if _is_cash(a))
    inflows, outflows = _top_txns(entries, accts)
    return {
        "revenue_minor": revenue,
        "expenses_minor": expenses,
        "net_profit_minor": revenue - expenses,
        "cash_minor": cash,
        "monthly": _monthly12(entries, accts),
        "inflows": inflows,
        "outflows": outflows,
    }
