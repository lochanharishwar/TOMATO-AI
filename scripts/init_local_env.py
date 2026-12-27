from pathlib import Path
from getpass import getpass
import secrets
import shutil

from dotenv import set_key

ROOT = Path(__file__).resolve().parents[1]

env = ROOT / ".env"

if env.exists():
    print(".env already exists. Existing values preserved.")
else:
    shutil.copyfile(ROOT / ".env.example", env)

    dp = secrets.token_hex(24)
    rp = secrets.token_hex(24)

    values = {
        "APP_PORT": "8080",
        "SECRET_KEY": secrets.token_hex(32),
        "ADMIN_PASSWORD": secrets.token_urlsafe(24),
        "POSTGRES_USER": "tomato",
        "POSTGRES_DB": "tomato",
        "POSTGRES_PASSWORD": dp,
        "REDIS_PASSWORD": rp,
        "DATABASE_URL": (
            "postgresql+asyncpg://tomato:"
            + dp
            + "@127.0.0.1:5433/tomato"
        ),
        "REDIS_URL": (
            "redis://:" + rp + "@127.0.0.1:6380/0"
        ),
        "GEMINI_MODEL": "gemini-2.5-flash",
        "GROQ_MODEL": "qwen/qwen3.8-27b",
        "EMBEDDING_MODEL": "gemini-embedding-001",
        "GEMINI_API_KEY": getpass("Enter Gemini API key: "),
        "GROQ_API_KEY": getpass("Enter Groq API key: "),
        "ENABLE_EVAL_HOOKS": "false",
        "ENABLE_CHAOS_TESTING": "false",
    }

    for name, value in values.items():
        set_key(str(env), name, value, quote_mode="never")

    print("Local environment created securely.")

frontend = ROOT / "frontend/.env"

if not frontend.exists():
    shutil.copyfile(
        ROOT / "frontend/.env.example",
        frontend,
    )

print("Environment setup complete.")