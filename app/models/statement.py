"""Schemas for the bank-statement expense importer (analyze + commit)."""

from typing import List, Optional

from pydantic import BaseModel


class RawRow(BaseModel):
    """One parsed CSV row from the client (amounts in major units)."""

    date: Optional[str] = None        # ISO date (YYYY-MM-DD), already normalized client-side
    description: str = ""
    debit: float = 0
    credit: float = 0
    reference: Optional[str] = None


class AnalyzeRequest(BaseModel):
    rows: List[RawRow]


class AnalyzedRow(BaseModel):
    date: Optional[str] = None
    description: str
    amount_minor: int                 # the debit, in minor units
    kind: str                         # card | transfer_out | atm | bank_fee | other
    vendor: str
    vendor_key: str
    method: Optional[str] = None
    reference: Optional[str] = None
    suggested_account_id: Optional[str] = None
    suggested_account_code: Optional[str] = None


class AnalyzeResponse(BaseModel):
    rows: List[AnalyzedRow]
    debit_count: int
    credit_count: int                 # skipped (income, not expenses)


class CommitRow(BaseModel):
    date: Optional[str] = None
    amount_minor: int
    account_id: str                   # chosen expense category
    pay_from_id: str                  # bank/cash account the statement belongs to
    vendor: Optional[str] = None
    method: Optional[str] = None
    memo: Optional[str] = None


class CommitRequest(BaseModel):
    rows: List[CommitRow]


class CommitResponse(BaseModel):
    created: int
    failed: List[dict]
