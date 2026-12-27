from openai import AsyncOpenAI
from backend.core.config import get_settings


def create_provider_client(provider: str):
    settings = get_settings()

    configurations = {
        "gemini": (
            settings.gemini_api_key.get_secret_value(),
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        ),
        "groq": (
            settings.groq_api_key.get_secret_value(),
            "https://api.groq.com/openai/v1",
        ),
    }

    if provider not in configurations:
        raise ValueError("Unknown provider")

    key, url = configurations[provider]

    if not key:
        raise ValueError(f"{provider} API key is missing")

    return AsyncOpenAI(
        api_key=key,
        base_url=url,
        timeout=settings.provider_timeout_seconds,
        max_retries=0,
    )


class ProviderClient:
    def __init__(self, provider: str):
        self.provider = provider
        self.client = create_provider_client(provider)

    async def complete(self, model, messages, **options):
        response = await self.client.chat.completions.create(
            model=model,
            messages=messages,
            **options,
        )

        return response.model_dump(exclude_none=True)

    async def stream(self, model, messages, **options):
        stream = await self.client.chat.completions.create(
            model=model,
            messages=messages,
            stream=True,
            stream_options={"include_usage": True},
            **options,
        )

        async with stream:
            async for chunk in stream:
                yield chunk.model_dump(exclude_none=True)

    async def close(self):
        await self.client.close()