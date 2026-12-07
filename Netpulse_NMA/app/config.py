import os
from datetime import timedelta
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import urlsplit

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION = timedelta(minutes=30)
DEFAULT_CORS_ORIGINS = "http://127.0.0.1:5173,http://localhost:5173"

load_dotenv(ENV_FILE)


def get_jwt_secret_key() -> str:
    key = os.environ.get("JWT_SECRET_KEY", "")
    if len(key.strip().encode("utf-8")) < 32:
        raise RuntimeError("Set JWT_SECRET_KEY to a strong secret of at least 32 bytes.")
    return key


def get_cors_origins() -> list[str]:
    origins = os.environ.get("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    result = list(dict.fromkeys(origin.strip() for origin in origins.split(",") if origin.strip()))
    for origin in result:
        url = urlsplit(origin)
        if (
            url.scheme not in {"http", "https"} or not url.hostname
            or url.username is not None or "*" in origin
            or url.path or url.query or url.fragment
            or origin != f"{url.scheme}://{url.netloc}"
        ):
            raise ValueError("CORS_ORIGINS must contain exact HTTP(S) origins, without paths.")
    return result


def generate_local_secret() -> None:
    if os.environ.get("JWT_SECRET_KEY"):
        get_jwt_secret_key()
        print("JWT_SECRET_KEY is already configured; nothing was changed.")
        return
    key = token_urlsafe(48)
    try:
        fd = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit("Existing .env was left unchanged; set JWT_SECRET_KEY in it.") from None
    with os.fdopen(fd, "w") as local_env:
        local_env.write(f"JWT_SECRET_KEY={key}\n")
    print("Created the ignored local .env with a random JWT signing secret.")


if __name__ == "__main__":
    generate_local_secret()
