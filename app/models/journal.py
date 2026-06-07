from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


class JournalLine(BaseModel):
    account_id: str
    debit_minor: int = 0
    credit_minor: int = 0

    @model_validator(mode="after")
    def _one_side_only(self):
        if self.debit_minor < 0 or self.credit_minor < 0:
            raise ValueError("debit/credit cannot be negative")
        if bool(self.debit_minor) == bool(self.credit_minor):
            raise ValueError("each line must have exactly one of debit or credit > 0")
        return self


class JournalEntryCreate(BaseModel):
    date: Optional[str] = None  # ISO date; defaults to now
    memo: Optional[str] = None
    source: str = "manual"  # manual | invoice | payment | void
    source_id: Optional[str] = None
    # Free-form metadata (e.g. expense vendor, payment_method, tax_minor, deductible).
    meta: Optional[dict] = None
    lines: List[JournalLine] = Field(min_length=2)

    @model_validator(mode="after")
    def _balanced(self):
        debits = sum(l.debit_minor for l in self.lines)
        credits = sum(l.credit_minor for l in self.lines)
        if debits != credits:
            raise ValueError(
                f"entry not balanced: debits {debits} != credits {credits}"
            )
        if debits == 0:
            raise ValueError("entry total cannot be zero")
        return self


class JournalEntry(JournalEntryCreate):
    id: str
    business_id: str
    created_at: str


def new_journal_record(data: JournalEntryCreate, business_id: str) -> dict:
    return {
        "id": str(uuid4()),
        "business_id": business_id,
        "date": data.date or datetime.now(timezone.utc).isoformat(),
        "memo": data.memo,
        "source": data.source,
        "source_id": data.source_id,
        "meta": data.meta,
        "lines": [l.model_dump() for l in data.lines],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
