from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.auth import DatabaseSession, get_current_user, unauthorized
from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post(
    "/login", response_model=TokenResponse,
    responses={
        401: {"description": "Invalid credentials"},
        422: {"description": "Invalid login request"},
    },
)
def login(data: LoginRequest, session: DatabaseSession) -> TokenResponse:
    user = session.scalar(select(UserRow).where(UserRow.username == data.username))
    valid = verify_password(data.password.get_secret_value(), user.hashed_password if user else None)
    if not valid or user is None or not user.is_active:
        raise unauthorized()
    return TokenResponse(access_token=create_access_token(user))


@router.get("/me", response_model=UserResponse)
def me(user: Annotated[UserRow, Depends(get_current_user)]) -> UserResponse:
    return UserResponse.model_validate(user)
