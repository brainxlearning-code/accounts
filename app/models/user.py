from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    full_name: str = Field(min_length=1)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserPublic(BaseModel):
    """User shape returned to clients — never includes the password hash."""

    id: str
    email: EmailStr
    full_name: str
    created_at: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


def new_user_record(data: UserCreate, password_hash: str) -> dict:
    """Build the stored user dict (includes password_hash)."""
    return {
        "id": str(uuid4()),
        "email": data.email.lower(),
        "password_hash": password_hash,
        "full_name": data.full_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def to_public(record: dict) -> UserPublic:
    return UserPublic(
        id=record["id"],
        email=record["email"],
        full_name=record["full_name"],
        created_at=record["created_at"],
    )
