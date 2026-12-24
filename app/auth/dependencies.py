from __future__ import annotations

from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer

from app.auth.config import AUTH_COOKIE, LOCAL_HOSTS, LOCAL_MODE
from app.auth.jwt import decode_access_token
from app.database import get_user_by_id, upsert_user

_bearer_scheme = OAuth2PasswordBearer(tokenUrl="/auth/callback", auto_error=False)

@lru_cache(maxsize=1)
def _this_laptop() -> dict:
    return upsert_user(github_id=0, login="local", email=None, name="This laptop", avatar_url="")


def _local_user(request: Request) -> dict:
    """The one user of an app without sign-in. Refuses anything not from this computer."""
    client = request.client.host if request.client else ""
    # The Host check stops a website that points its own name at 127.0.0.1.
    if client not in LOCAL_HOSTS or request.url.hostname not in LOCAL_HOSTS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Without GitHub sign-in, OmniQuery only answers this computer.",
        )
    return _this_laptop()


def get_current_user(
    request: Request,
    bearer_token: str | None = Depends(_bearer_scheme),
) -> dict:
    if LOCAL_MODE:
        return _local_user(request)

    token = request.cookies.get(AUTH_COOKIE) or bearer_token

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    user_id: str | None = payload.get("sub")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload missing 'sub' claim.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = get_user_by_id(int(user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user

def get_optional_user(
    request: Request,
    bearer_token: str | None = Depends(_bearer_scheme),
) -> dict | None:
    try:
        return get_current_user(request, bearer_token)
    except HTTPException:
        return None
