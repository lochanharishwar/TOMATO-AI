import argparse
import importlib
import os

from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values


SUITES = {
    "gateway": "scripts.verify_gateway",
    "budgets": "scripts.verify_budgets",
    "guardrails": "scripts.verify_guardrails",
    "prompts": "scripts.verify_prompts",
    "observability": "scripts.verify_observability",
    "refund_agent": "scripts.verify_refund_agent",
}


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "suites",
        nargs="+",
        choices=SUITES,
    )

    args = parser.parse_args()

    config = dotenv_values(".env.cloud")

    required = [
        "LIVE_URL",
        "DATABASE_URL",
        "REDIS_URL",
        "SECRET_KEY",
        "ADMIN_PASSWORD",
    ]

    for key in required:
        if not config.get(key):
            raise RuntimeError(f"Missing cloud configuration: {key}")

    origin = config["LIVE_URL"].rstrip("/")

    if origin != "https://tomato-ai-platform-bec8.onrender.com":
        raise RuntimeError("Unexpected live deployment URL")

    database_host = urlsplit(config["DATABASE_URL"]).hostname or ""

    if not database_host.endswith(".neon.tech"):
        raise RuntimeError("Expected the cloud Neon database")

    os.environ.update({
        key: value
        for key, value in config.items()
        if value is not None
    })

    print("Testing public URL:", origin)
    print("Mode: REAL CLOUD HTTP REQUESTS")

    with httpx.Client(timeout=90) as client:
        ready = client.get(origin + "/ready")
        ready.raise_for_status()

        assert ready.json()["status"] == "ready"

    for suite in args.suites:

        print("\n========================================")
        print("LIVE TEST SUITE:", suite.upper())
        print("========================================")

        module = importlib.import_module(SUITES[suite])

        def remote_client(_app, **kwargs):

            headers = {}

            if suite in ("gateway", "budgets"):
                headers["X-Tomato-Cache"] = "bypass"

            return httpx.Client(
                base_url=origin,
                timeout=httpx.Timeout(
                    120.0,
                    connect=20.0,
                ),
                headers=headers,
            )

        # Reuse existing assertions with a real remote
        # HTTP client instead of the in-process TestClient.

        module.TestClient = remote_client

        module.main()

        print("CLOUD SUITE PASSED:", suite)

    print("\nALL SELECTED CLOUD VERIFICATIONS PASSED")


if __name__ == "__main__":
    main()