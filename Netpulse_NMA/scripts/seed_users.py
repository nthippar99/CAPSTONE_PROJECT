"""Create local demo accounts without replacing existing users."""

from contextlib import contextmanager
import os

from sqlalchemy import select

import app.db.database as database
from app.db.models import UserRow
from app.security import hash_password


def seed_users() -> tuple[int, int]:
    accounts = (
        ("admin", "admin", os.environ.get("DEMO_ADMIN_PASSWORD", "")),
        ("viewer", "viewer", os.environ.get("DEMO_VIEWER_PASSWORD", "")),
    )
    if any(not password.strip() or not 12 <= len(password) <= 1024 for _, _, password in accounts):
        raise ValueError("Set both demo passwords to 12-1024 characters in the local .env file.")

    UserRow.__table__.create(bind=database.engine, checkfirst=True)
    inserted = 0
    skipped = 0
    with contextmanager(database.get_session)() as session:
        for username, role, password in accounts:
            if session.scalar(select(UserRow.id).where(UserRow.username == username)) is not None:
                skipped += 1
                continue
            session.add(UserRow(
                username=username, role=role, hashed_password=hash_password(password), is_active=True,
            ))
            inserted += 1
    return inserted, skipped


def main() -> None:
    try:
        inserted, skipped = seed_users()
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"User seed complete: inserted={inserted}, skipped={skipped}")


if __name__ == "__main__":
    main()