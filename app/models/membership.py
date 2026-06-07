import enum
from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel


class Role(str, enum.Enum):
    owner = "owner"
    accountant = "accountant"
    manager = "manager"
    employee = "employee"
    viewer = "viewer"


class Membership(BaseModel):
    id: str
    user_id: str
    business_id: str
    role: Role
    created_at: str


def new_membership_record(user_id: str, business_id: str, role: Role) -> dict:
    return {
        "id": str(uuid4()),
        "user_id": user_id,
        "business_id": business_id,
        "role": role.value,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
