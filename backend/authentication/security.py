import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.core.config import get_settings

bearer = HTTPBearer(auto_error=False)


def generate_api_key() -> str:
    return "tmt_" + secrets.token_urlsafe(32)


def hash_api_key(api_key: str) -> str:
    secret = get_settings().secret_key.get_secret_value()

    return hmac.new(
        secret.encode(),
        api_key.encode(),
        hashlib.sha256,
    ).hexdigest()


def create_admin_token() -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)

    return jwt.encode(
        {
            "sub": "admin",
            "role": "admin",
            "iat": now,
            "exp": now + timedelta(hours=8),
            "iss": "tomato-ai",
            "aud": "tomato-admin",
        },
        settings.secret_key.get_secret_value(),
        algorithm="HS256",
    )


def verify_admin_password(password: str) -> bool:
    expected = get_settings().admin_password.get_secret_value()

    return bool(expected) and hmac.compare_digest(
        password.encode(),
        expected.encode(),
    )


async def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = jwt.decode(
            credentials.credentials,
            get_settings().secret_key.get_secret_value(),
            algorithms=["HS256"],
            audience="tomato-admin",
            issuer="tomato-ai",
            options={"require": ["exp", "iat", "sub"]},
        )

        if payload.get("role") != "admin":
            raise HTTPException(
                403, "Administrator access required"
            )

        return payload

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )