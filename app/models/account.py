import enum
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class AccountType(str, enum.Enum):
    asset = "asset"
    liability = "liability"
    equity = "equity"
    income = "income"
    expense = "expense"
    cogs = "cogs"


class AccountCreate(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    type: AccountType
    parent_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    opening_balance_minor: int = 0
    is_active: bool = True


class AccountUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    type: Optional[AccountType] = None
    parent_id: Optional[str] = None
    tags: Optional[List[str]] = None
    opening_balance_minor: Optional[int] = None
    is_active: Optional[bool] = None


class Account(BaseModel):
    id: str
    business_id: str
    code: str
    name: str
    type: AccountType
    parent_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    opening_balance_minor: int = 0
    is_active: bool = True
    created_at: str
    # Until the Journal exists, balance == opening balance.
    balance_minor: int = 0


def new_account_record(data: AccountCreate, business_id: str) -> dict:
    return {
        "id": str(uuid4()),
        "business_id": business_id,
        "code": data.code,
        "name": data.name,
        "type": data.type.value,
        "parent_id": data.parent_id,
        "tags": data.tags,
        "opening_balance_minor": data.opening_balance_minor,
        "is_active": data.is_active,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def apply_update(data: AccountUpdate) -> dict:
    """Return only the changed fields from a partial update."""
    changes = data.model_dump(exclude_unset=True)
    if "type" in changes and changes["type"] is not None:
        t = changes["type"]
        changes["type"] = t.value if hasattr(t, "value") else t
    return changes


def to_read(record: dict) -> Account:
    """Build the read model, computing balance_minor (opening only, for now)."""
    return Account(**record, balance_minor=record.get("opening_balance_minor", 0))
