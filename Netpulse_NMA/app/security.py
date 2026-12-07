from datetime import datetime, timezone
import hmac
import re
from secrets import token_urlsafe

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.config import JWT_ALGORITHM, JWT_EXPIRATION, get_jwt_secret_key
from app.db.models import UserRow

_password_hasher = PasswordHash((Argon2Hasher(),))
_dummy_hash = _password_hasher.hash(token_urlsafe(32))


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    try:
        matches = _password_hasher.verify(
            password, _dummy_hash if stored_hash is None else stored_hash
        )
    except (UnknownHashError, HashVerificationError):
        _password_hasher.verify(password, _dummy_hash)
        return False
    return stored_hash is not None and matches


def _credential_version(stored_hash: str, key: str) -> str:
    # Bind tokens to this credential even if SQLite later reuses the user ID.
    return hmac.digest(key.encode(), b"netpulse:credential:" + stored_hash.encode(), "sha256").hex()


def create_access_token(user: UserRow) -> str:
    now = datetime.now(timezone.utc)
    key = get_jwt_secret_key()
    return jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "exp": now + JWT_EXPIRATION,
            "ver": _credential_version(user.hashed_password, key),
        },
        key,
        algorithm=JWT_ALGORITHM,
    )


def read_access_token(token: str) -> tuple[int, str]:
    if len(token) > 4096:
        raise jwt.InvalidTokenError()
    claims = jwt.decode(
        token,
        get_jwt_secret_key(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "iat", "exp", "ver"]},
    )
    subject, version = claims["sub"], claims["ver"]
    if (
        not isinstance(subject, str) or re.fullmatch(r"[1-9][0-9]{0,18}", subject) is None
        or int(subject) > 2**63 - 1
        or type(claims["iat"]) is not int or type(claims["exp"]) is not int
        or claims["exp"] <= claims["iat"]
        or not isinstance(version, str) or re.fullmatch(r"[0-9a-f]{64}", version) is None
    ):
        raise jwt.InvalidTokenError()
    return int(subject), version


def token_matches_user(version: str, user: UserRow) -> bool:
    return hmac.compare_digest(
        version, _credential_version(user.hashed_password, get_jwt_secret_key())
    )
