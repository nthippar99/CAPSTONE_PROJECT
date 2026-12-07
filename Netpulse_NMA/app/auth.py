from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.db.database import get_session
from app.db.models import UserRow
from app.security import read_access_token, token_matches_user

DatabaseSession = Annotated[Session, Depends(get_session, scope="function")]
_bearer = HTTPBearer(auto_error=False, bearerFormat="JWT")


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Invalid credentials or token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DatabaseSession,
) -> UserRow:
    if credentials is None:
        raise unauthorized()
    try:
        user_id, version = read_access_token(credentials.credentials)
    except InvalidTokenError:
        raise unauthorized() from None

    user = session.get(UserRow, user_id)
    if user is None or not user.is_active or not token_matches_user(version, user):
        raise unauthorized()
    return user


def require_admin(user: Annotated[UserRow, Depends(get_current_user)]) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Insufficient permissions")
