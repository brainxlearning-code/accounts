from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import ValidationError

from app.core.config import settings
from app.models.token import TokenPayload

# Storage backend: Postgres when DATABASE_URL is set, else JSON files.
# Both expose the same interface, so nothing downstream changes.
if settings.DATABASE_URL:
    from app.core.pg_storage import PgRepo as _Repo
else:
    from app.core.storage import JsonRepo as _Repo

# Shared repos (one logical collection each). Module-level singletons.
# PgRepo strips the ".json" suffix; JsonRepo uses it as the filename.
users_repo = _Repo("users.json")
businesses_repo = _Repo("businesses.json")
memberships_repo = _Repo("memberships.json")
accounts_repo = _Repo("accounts.json")
journal_repo = _Repo("journal.json")
customers_repo = _Repo("customers.json")
invoices_repo = _Repo("invoices.json")
# Nomod payment-gateway integration: one connection per business + ingested sales.
nomod_repo = _Repo("nomod_connections.json")
payments_repo = _Repo("payments.json")

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/auth/login"
)


def get_current_user(token: str = Depends(reusable_oauth2)) -> dict:
    """Decode the bearer token and return the stored user record."""
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (JWTError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )

    user = users_repo.get(str(token_data.sub))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


def require_membership(business_id: str, user_id: str) -> dict:
    """Return the user's membership for a business, or 403/404."""
    business = businesses_repo.get(business_id)
    if not business:
        raise HTTPException(status_code=404, detail="Business not found")
    membership = memberships_repo.find(
        lambda m: m["business_id"] == business_id and m["user_id"] == user_id
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this business",
        )
    return membership


def require_owner(business_id: str, user_id: str) -> dict:
    """Like require_membership, but the user must be the business owner."""
    membership = require_membership(business_id, user_id)
    if membership["role"] != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the business owner can perform this action",
        )
    return membership


def require_account_editor(business_id: str, user_id: str) -> dict:
    """Editing the books requires owner or accountant role."""
    membership = require_membership(business_id, user_id)
    if membership["role"] not in ("owner", "accountant"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an owner or accountant can edit the chart of accounts",
        )
    return membership
