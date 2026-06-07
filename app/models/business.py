import enum
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class BusinessType(str, enum.Enum):
    sole_prop = "sole_prop"
    llc = "llc"
    pvt_ltd = "pvt_ltd"
    partnership = "partnership"
    other = "other"


class BusinessStatus(str, enum.Enum):
    active = "active"
    archived = "archived"


class TaxIds(BaseModel):
    gst: Optional[str] = None
    vat: Optional[str] = None
    ein: Optional[str] = None
    pan: Optional[str] = None


class BusinessCreate(BaseModel):
    legal_name: str = Field(min_length=1)
    trade_name: Optional[str] = None
    business_type: BusinessType = BusinessType.sole_prop
    industry: Optional[str] = None
    country: Optional[str] = None  # ISO code, e.g. "IN", "AE", "US"
    currency: str = "USD"
    fiscal_year_start: str = "01-01"  # MM-DD
    timezone: str = "UTC"
    logo_url: Optional[str] = None
    website: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    tax_ids: TaxIds = Field(default_factory=TaxIds)


class BusinessUpdate(BaseModel):
    """All fields optional — only provided keys are applied."""

    legal_name: Optional[str] = None
    trade_name: Optional[str] = None
    business_type: Optional[BusinessType] = None
    industry: Optional[str] = None
    country: Optional[str] = None
    currency: Optional[str] = None
    fiscal_year_start: Optional[str] = None
    timezone: Optional[str] = None
    logo_url: Optional[str] = None
    website: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    tax_ids: Optional[TaxIds] = None


class Business(BaseModel):
    id: str
    legal_name: str
    trade_name: Optional[str] = None
    business_type: BusinessType
    industry: Optional[str] = None
    country: Optional[str] = None
    currency: str
    fiscal_year_start: str
    timezone: str
    logo_url: Optional[str] = None
    website: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    tax_ids: TaxIds = Field(default_factory=TaxIds)
    status: BusinessStatus = BusinessStatus.active
    archived_at: Optional[str] = None
    created_by: str
    created_at: str


class BusinessWithRole(Business):
    """Business plus the requesting user's role in it."""

    my_role: str


def new_business_record(data: BusinessCreate, created_by: str) -> dict:
    return {
        "id": str(uuid4()),
        "legal_name": data.legal_name,
        "trade_name": data.trade_name,
        "business_type": data.business_type.value,
        "industry": data.industry,
        "country": data.country,
        "currency": data.currency.upper(),
        "fiscal_year_start": data.fiscal_year_start,
        "timezone": data.timezone,
        "logo_url": data.logo_url,
        "website": data.website,
        "email": data.email,
        "phone": data.phone,
        "address": data.address,
        "tax_ids": data.tax_ids.model_dump(),
        "status": BusinessStatus.active.value,
        "archived_at": None,
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def apply_update(record: dict, data: BusinessUpdate) -> dict:
    """Return the changed fields from a partial update (excludes unset keys)."""
    changes = data.model_dump(exclude_unset=True)
    if "currency" in changes and changes["currency"]:
        changes["currency"] = changes["currency"].upper()
    if "business_type" in changes and changes["business_type"] is not None:
        bt = changes["business_type"]
        changes["business_type"] = bt.value if hasattr(bt, "value") else bt
    if "tax_ids" in changes and changes["tax_ids"] is not None:
        ti = changes["tax_ids"]
        changes["tax_ids"] = ti.model_dump() if hasattr(ti, "model_dump") else ti
    return changes
