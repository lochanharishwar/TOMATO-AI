from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.authentication.security import (
    create_admin_token,
    require_admin,
    verify_admin_password,
)

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=512)


LOGIN_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], 60)
end
return count
"""


@router.post("/login")
async def login(body: LoginRequest, request: Request):
    ip = request.client.host if request.client else "unknown"

    count = await request.app.state.redis.eval(
        LOGIN_LIMIT_SCRIPT,
        1,
        f"tomato:admin:login:{ip}",
    )

    if count > 10:
        raise HTTPException(
            status_code=429,
            detail="Too many login attempts",
            headers={"Retry-After": "60"},
        )

    if not verify_admin_password(body.password):
        raise HTTPException(401, "Invalid credentials")

    return {
        "access_token": create_admin_token(),
        "token_type": "bearer",
        "expires_in": 28800,
    }


@router.get("/me")
async def current_user(admin=Depends(require_admin)):
    return {
        "username": admin["sub"],
        "role": admin["role"],
    }