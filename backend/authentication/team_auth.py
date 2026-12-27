from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials

from backend.authentication.security import bearer, hash_api_key


async def require_team(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    if credentials is None:
        raise HTTPException(
            401,
            "Missing API key",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raw_key = credentials.credentials

    if not raw_key.startswith("tmt_"):
        raise HTTPException(401, "Invalid API key")

    row = await request.app.state.db.fetchrow(
        """
        SELECT t.*, k.id AS api_key_id
        FROM api_keys k
        JOIN teams t ON t.id = k.team_id
        WHERE k.key_hash = $1
          AND k.active = TRUE
          AND (k.expires_at IS NULL OR k.expires_at > NOW())
        """,
        hash_api_key(raw_key),
    )

    if not row:
        raise HTTPException(401, "Invalid or expired API key")

    if row["status"] != "active":
        raise HTTPException(403, "Team is suspended")

    team = dict(row)
    request.state.team = team

    return team