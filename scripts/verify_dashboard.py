from fastapi.testclient import TestClient

from backend.main import app
from backend.core.config import get_settings

with TestClient(app) as client:

    response = client.post(
        "/api/auth/login",
        json={
            "password":
            get_settings().admin_password.get_secret_value()
        },
    )

    response.raise_for_status()

    headers = {
        "Authorization":
        "Bearer "+response.json()["access_token"]
    }

    for path in [
        "/api/teams",
        "/api/analytics/overview?hours=168",
        "/api/analytics/overview?hours=24&provider=gemini",
        "/api/analytics/overview?hours=24&offset_hours=24",
        "/api/traces?hours=168&limit=6",
        "/api/observability/health",
    ]:

        response = client.get(path,headers=headers)

        response.raise_for_status()

        print("PASSED:",path)

print("ALL DASHBOARD API CHECKS PASSED")