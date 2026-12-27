import asyncio
import os

from deployment.bootstrap import bootstrap


def main():

    required = [
        "DATABASE_URL",
        "REDIS_URL",
        "SECRET_KEY",
        "ADMIN_PASSWORD",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
    ]

    missing = [
        key for key in required
        if not os.environ.get(key)
    ]

    if missing:
        raise RuntimeError(
            "Missing deployment configuration: "
            + ", ".join(missing)
        )

    if os.environ.get(
        "TOMATO_BOOTSTRAP", "true"
    ).lower() == "true":

        asyncio.run(bootstrap())

    port = os.environ.get("PORT", "8080")

    os.execvp(
        "uvicorn",
        [
            "uvicorn",
            "backend.production:app",
            "--host",
            "0.0.0.0",
            "--port",
            port,
        ],
    )


if __name__ == "__main__":
    main()