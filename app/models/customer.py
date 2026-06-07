from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1)
    email: Optional[str] = None
    phone: Optional[str] = None
    tax_id: Optional[str] = None
    billing_address: Optional[str] = None
    payment_terms_days: int = 30


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    tax_id: Optional[str] = None
    billing_address: Optional[str] = None
    payment_terms_days: Optional[int] = None


class Customer(BaseModel):
    id: str
    business_id: str
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    tax_id: Optional[str] = None
    billing_address: Optional[str] = None
    payment_terms_days: int = 30
    created_at: str


def new_customer_record(data: CustomerCreate, business_id: str) -> dict:
    return {
        "id": str(uuid4()),
        "business_id": business_id,
        "name": data.name,
        "email": data.email,
        "phone": data.phone,
        "tax_id": data.tax_id,
        "billing_address": data.billing_address,
        "payment_terms_days": data.payment_terms_days,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def apply_update(data: CustomerUpdate) -> dict:
    return data.model_dump(exclude_unset=True)
