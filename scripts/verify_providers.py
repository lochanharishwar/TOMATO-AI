import asyncio
import time
import sys

import httpx

from dotenv import set_key
from pathlib import Path

from backend.core.config import get_settings
from backend.database.connection import create_database_pool
from backend.providers.client import ProviderClient
from backend.providers.embeddings import create_embedding

ROOT = Path(__file__).resolve().parents[1]
settings = get_settings()

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Retrieve an order by ID",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"}
                },
                "required": ["order_id"],
            },
        },
    }
]


async def discover():
    gemini_models = []
    embedding_models = []

    async with httpx.AsyncClient(timeout=30) as client:
        params = {"pageSize": 100}

        while True:
            response = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={
                    "x-goog-api-key":
                    settings.gemini_api_key.get_secret_value()
                },
                params=params,
            )

            if response.status_code != 200:
                raise RuntimeError(
                    f"Gemini discovery HTTP {response.status_code}"
                )

            data = response.json()

            for model in data.get("models", []):
                name = model["name"].removeprefix("models/")
                methods = model.get("supportedGenerationMethods", [])

                if "generateContent" in methods:
                    gemini_models.append(name)

                if "embedContent" in methods:
                    embedding_models.append(name)

            token = data.get("nextPageToken")

            if not token:
                break

            params["pageToken"] = token

        response = await client.get(
            "https://api.groq.com/openai/v1/models",
            headers={
                "Authorization": "Bearer " +
                settings.groq_api_key.get_secret_value()
            },
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"Groq discovery HTTP {response.status_code}"
            )

        groq_models = [
            model["id"]
            for model in response.json().get("data", [])
            if model.get("active", True)
        ]

    return gemini_models, groq_models, embedding_models


def candidates(available, preferred, predicate):
    result = [
        name for name in preferred
        if name and name in available
    ]

    result.extend(
        name for name in available
        if predicate(name.lower()) and name not in result
    )

    return result


async def verify_model(provider, models):
    adapter = ProviderClient(provider)

    try:
        for model in models[:5]:
            print(f"\nTesting {provider}: {model}")

            try:
                started = time.perf_counter()

                response = await adapter.complete(
                    model,
                    [
                        {
                            "role": "user",
                            "content": "Reply with the word TOMATO.",
                        }
                    ],
                    max_tokens=256,
                )

                latency = round(
                    (time.perf_counter() - started) * 1000, 2
                )

                content = response["choices"][0]["message"].get(
                    "content", ""
                )

                usage = response.get("usage") or {}

                if not content or not usage.get("total_tokens"):
                    raise RuntimeError("Missing content or usage")

                print("Text generation: PASSED")
                print("Response:", content[:100])
                print("Latency:", latency, "ms")
                print("Token usage:", usage.get("total_tokens"))

                chunks = 0
                streamed_text = ""
                stream_usage = None

                async for chunk in adapter.stream(
                    model,
                    [
                        {
                            "role": "user",
                            "content": "Count from one to five.",
                        }
                    ],
                    max_tokens=256,
                ):
                    chunks += 1

                    if chunk.get("usage"):
                        stream_usage = chunk["usage"]

                    for choice in chunk.get("choices", []):
                        streamed_text += (
                            choice.get("delta", {}).get("content") or ""
                        )

                if not streamed_text:
                    raise RuntimeError("Empty streaming response")

                print("Streaming: PASSED")
                print("Stream chunks:", chunks)
                print(
                    "Streaming usage:",
                    "AVAILABLE" if stream_usage else "NOT RETURNED"
                )

                tool_response = await adapter.complete(
                    model,
                    [
                        {
                            "role": "user",
                            "content": (
                                "Use the get_order tool to retrieve "
                                "order ORD-1001. Do not answer directly."
                            ),
                        }
                    ],
                    tools=TOOLS,
                    tool_choice="auto",
                    max_tokens=256,
                )

                calls = tool_response["choices"][0]["message"].get(
                    "tool_calls", []
                )

                if not any(
                    call.get("function", {}).get("name") == "get_order"
                    for call in calls
                ):
                    raise RuntimeError("Tool call not returned")

                print("Function calling: PASSED")

                return model, latency

            except Exception as exc:
                print(
                    "Model test failed:",
                    type(exc).__name__,
                    "HTTP",
                    getattr(exc, "status_code", "N/A"),
                )

        raise RuntimeError(
            f"No tested model passed for {provider}"
        )

    finally:
        await adapter.close()


async def main():
    print("\n[1] Discovering real provider models")

    gemini, groq, embeddings = await discover()

    print("Gemini authentication: PASSED")
    print("Gemini models:", ", ".join(gemini))
    print("Groq authentication: PASSED")
    print("Groq models:", ", ".join(groq))
    print("Embedding models:", ", ".join(embeddings))

    gemini_candidates = candidates(
        gemini,
        [
            settings.gemini_model,
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
            "gemini-3-flash-preview",
        ],
        lambda name: (
            "gemini" in name
            and "flash" in name
            and not any(
                x in name for x in
                ("image", "audio", "tts", "live", "robotics")
            )
        ),
    )

    groq_candidates = candidates(
        groq,
        [
            settings.groq_model,
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
        ],
        lambda name: (
            any(x in name for x in ("llama", "qwen", "gpt-oss"))
            and not any(
                x in name for x in
                ("guard", "safeguard", "prompt-guard")
            )
        ),
    )

    print("\n[2] Testing Gemini")

    gemini_model, gemini_latency = await verify_model(
        "gemini", gemini_candidates
    )

    print("\n[3] Testing Groq")

    groq_model, groq_latency = await verify_model(
        "groq", groq_candidates
    )

    print("\n[4] Testing semantic embeddings")

    embedding_candidates = candidates(
        embeddings,
        [
            settings.embedding_model,
            "gemini-embedding-001",
        ],
        lambda name: "embedding" in name,
    )

    embedding_model = None

    for model in embedding_candidates[:5]:
        try:
            vector = await create_embedding(
                "Tomato AI semantic cache test",
                model=model,
            )

            if len(vector) == 768:
                embedding_model = model
                print("Embedding model:", model)
                print("Dimensions:", len(vector))
                print("Semantic embeddings: PASSED")
                break

        except Exception as exc:
            print(
                "Embedding test failed:",
                type(exc).__name__,
            )

    if not embedding_model:
        raise RuntimeError("No working 768-dimensional embedding model")

    print("\n[5] Saving verified model configuration")

    pool = await create_database_pool()

    try:
        async with pool.acquire() as connection:
            async with connection.transaction():
                for provider, model, latency in [
                    ("gemini", gemini_model, gemini_latency),
                    ("groq", groq_model, groq_latency),
                ]:
                    result = await connection.execute(
                        """
                        UPDATE providers
                        SET model = $1,
                            average_latency_ms = $2,
                            enabled = TRUE
                        WHERE name = $3
                        """,
                        model, latency, provider,
                    )

                    if result != "UPDATE 1":
                        raise RuntimeError(
                            f"Missing provider record: {provider}"
                        )

                    print(f"{provider}: database updated")

    finally:
        await pool.close()

    for key, value in {
        "GEMINI_MODEL": gemini_model,
        "GROQ_MODEL": groq_model,
        "EMBEDDING_MODEL": embedding_model,
    }.items():
        set_key(
            str(ROOT / ".env"),
            key,
            value,
            quote_mode="never",
        )

    print("\n--- VERIFIED CONFIGURATION ---")
    print("Gemini:", gemini_model)
    print("Groq:", groq_model)
    print("Embeddings:", embedding_model)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(
            "\nPROVIDER VERIFICATION FAILED:",
            type(exc).__name__,
            "HTTP",
            getattr(exc, "status_code", "N/A"),
        )
        sys.exit(1)