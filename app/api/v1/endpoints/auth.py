from fastapi import APIRouter, Depends, HTTPException

from app.core import security
from app.deps import get_current_user, users_repo
from app.models.user import (
    AuthResponse,
    LoginRequest,
    UserCreate,
    UserPublic,
    new_user_record,
    to_public,
)

router = APIRouter()


def _issue(user_record: dict) -> AuthResponse:
    token = security.create_access_token(user_record["id"])
    return AuthResponse(access_token=token, user=to_public(user_record))


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(data: UserCreate) -> AuthResponse:
    email = data.email.lower()
    if users_repo.find(lambda u: u["email"] == email):
        raise HTTPException(status_code=400, detail="Email already registered")
    record = new_user_record(data, security.get_password_hash(data.password))
    users_repo.add(record)
    return _issue(record)


@router.post("/login", response_model=AuthResponse)
def login(data: LoginRequest) -> AuthResponse:
    email = data.email.lower()
    user = users_repo.find(lambda u: u["email"] == email)
    if not user or not security.verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    return _issue(user)


@router.get("/me", response_model=UserPublic)
def me(current_user: dict = Depends(get_current_user)) -> UserPublic:
    return to_public(current_user)
