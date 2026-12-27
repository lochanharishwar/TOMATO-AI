from google import genai
from google.genai import types

from backend.core.config import get_settings


async def create_embedding(text: str, model: str | None = None):
    settings = get_settings()

    model = model or settings.embedding_model

    if not model:
        raise ValueError("Embedding model is not configured")

    client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value()
    )

    async with client.aio as async_client:
        response = await async_client.models.embed_content(
            model=model,
            contents=text,
            config=types.EmbedContentConfig(
                output_dimensionality=768,
            ),
        )

    if not response.embeddings:
        raise RuntimeError("Embedding response was empty")

    values = response.embeddings[0].values

    if values is None or len(values) != 768:
        raise RuntimeError("Invalid embedding dimensions")

    return list(values)