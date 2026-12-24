from __future__ import annotations

import os
import secrets

from dotenv import load_dotenv

load_dotenv()

def _require(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"[auth] Required environment variable '{name}' is not set. "
            f"Add it to your .env file."
        )
    return value

GITHUB_CLIENT_ID: str     = os.getenv("GITHUB_CLIENT_ID", "").strip()
if GITHUB_CLIENT_ID == "your_github_client_id":  # the .env.example placeholder
    GITHUB_CLIENT_ID = ""

# Without GitHub sign-in the app has one user, whoever is at this computer, and
# answers only requests that come from it.
LOCAL_MODE: bool = not GITHUB_CLIENT_ID
LOCAL_HOSTS = ("localhost", "127.0.0.1", "[::1]", "::1")

GITHUB_CLIENT_SECRET: str = "" if LOCAL_MODE else _require("GITHUB_CLIENT_SECRET")
GITHUB_REDIRECT_URI: str  = os.getenv(
    "GITHUB_REDIRECT_URI", "http://localhost:8000/auth/callback"
)

GITHUB_AUTHORIZE_URL   = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL       = "https://github.com/login/oauth/access_token"
GITHUB_USERINFO_URL    = "https://api.github.com/user"

# In local mode nothing is signed for longer than the server runs.
JWT_SECRET_KEY:     str = secrets.token_hex(32) if LOCAL_MODE else _require("JWT_SECRET_KEY")
if len(JWT_SECRET_KEY) < 32 or JWT_SECRET_KEY.startswith("replace_with"):
    # Anyone who can guess this key can sign in as anyone.
    raise RuntimeError(
        "[auth] JWT_SECRET_KEY is a placeholder or shorter than 32 characters. "
        'Make one with: python -c "import secrets; print(secrets.token_hex(32))"'
    )
JWT_ALGORITHM:      str = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "10080"))

SESSION_SECRET_KEY: str = os.getenv("SESSION_SECRET_KEY", JWT_SECRET_KEY)

AUTH_COOKIE = "oq_token"

# Send the auth cookie over HTTPS only. Must be true in any deployment served
# over HTTPS; false is only for http://localhost development.
COOKIE_SECURE: bool = os.getenv("COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes")
