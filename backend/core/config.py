from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Tomato AI Platform"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8080
    debug: bool = False

    secret_key: SecretStr
    admin_password: SecretStr
    database_url: SecretStr
    redis_url: SecretStr

    gemini_api_key: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")

    gemini_model: str = ""
    groq_model: str = ""
    embedding_model: str = ""

    default_routing_policy: str = "cheapest"
    default_rpm: int = 60
    default_budget_inr: float = 100
    default_token_budget: int = 100000

    cache_enabled: bool = True
    cache_similarity_threshold: float = 0.95
    cache_ttl_seconds: int = 3600

    provider_timeout_seconds: int = 30
    max_retries: int = 2
    circuit_breaker_threshold: int = 3
    circuit_breaker_cooldown_seconds: int = 30

    enable_eval_hooks: bool = False
    enable_chaos_testing: bool = False

    cors_origins: str = (
        "http://127.0.0.1:5173,http://localhost:5173"
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()