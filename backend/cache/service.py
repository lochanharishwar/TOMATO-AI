import hashlib
import json
import math
import re
import time
import uuid

from dataclasses import dataclass

from backend.core.config import get_settings
from backend.guardrails.policy import sanitize
from backend.providers.embeddings import create_embedding


STOP_WORDS = {
    "what", "is", "a", "an", "the", "of", "your",
    "how", "does", "do", "please", "explain",
    "tell", "me", "about", "describe", "define",
    "could", "you", "can", "would", "work",
    "works", "are", "in",
}


VOLATILE_WORDS = {
    "today", "tomorrow", "latest", "current", "now",
    "yesterday", "live", "my", "mine", "balance",
    "password", "otp", "tracking", "weather",
    "personal", "stock",
}


def anchors(text):
    words = re.findall(
        r"[\w]+",
        text.casefold(),
    )

    return tuple(
        word for word in words
        if word not in STOP_WORDS
    )



def embedding_text(text):

    text = re.sub(r"\s+", " ", text).strip()

    # Remove explicit courtesy phrases only.
    text = re.sub(
        r"^please,\s+",
        "",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r",\s*please(?=[.!?]?$)",
        "",
        text,
        flags=re.IGNORECASE,
    )

    return text.strip()


def safe_similarity(left, right):
    first = anchors(left)
    second = anchors(right)

    # Semantic matching requires matching meaningful
    # words in their original order.
    return len(first) >= 2 and first == second


def eligible(body, messages, pii_count, chaos, team, bypass):
    settings = get_settings()

    if not settings.cache_enabled:
        return False

    if not team["cache_enabled"]:
        return False

    if (
        body.stream
        or body.tools
        or body.tool_choice
        or body.response_format
        or pii_count
        or chaos
        or bypass
    ):
        return False

    if body.temperature is not None and body.temperature > 0.3:
        return False

    user_messages = [
        message for message in messages
        if message.get("role") == "user"
    ]

    if len(user_messages) != 1:
        return False

    if any(
        message.get("role") not in ("system", "user")
        for message in messages
    ):
        return False

    text = user_messages[0].get("content")

    if not isinstance(text, str):
        return False

    if not text.strip().endswith("?") and not text.lower().startswith(
        ("what ", "how ", "explain ", "define ", "describe ", "tell me ")
    ):
        return False

    if re.search(r"\d", text):
        return False

    if set(anchors(text)) & VOLATILE_WORDS:
        return False

    return True


def sha256(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()


def vector_string(vector):
    if len(vector) != 768:
        raise ValueError("Invalid embedding dimensions")

    if not all(math.isfinite(float(x)) for x in vector):
        raise ValueError("Invalid embedding values")

    return "[" + ",".join(str(float(x)) for x in vector) + "]"


async def record_metric(db, team_id, metric):

    columns = {
        "hit": "hits",
        "miss": "misses",
        "error": "errors",
        "bypass": "bypasses",
    }

    column = columns[metric]

    try:
        await db.execute(
            f"""
            INSERT INTO cache_metrics (
                team_id, {column}
            )
            VALUES ($1, 1)

            ON CONFLICT (team_id)
            DO UPDATE SET
                {column} = cache_metrics.{column} + 1,
                updated_at = NOW()
            """,
            team_id,
        )

    except Exception:
        # Metrics failure must not prevent completions.
        pass


@dataclass
class CacheLookup:
    context_hash: str = ""
    request_hash: str = ""
    prompt: str = ""

    embedding: str | None = None
    response: dict | None = None
    similarity: float | None = None

    status: str = "miss"
    match_type: str | None = None


async def lookup(db, team, body, messages, options):

    settings = get_settings()

    prompt = next(
        message["content"]
        for message in messages
        if message["role"] == "user"
    )

    context_hash = sha256({
        "model": body.model,
        "routing_policy": team["routing_policy"],
        "gemini_model": settings.gemini_model,
        "groq_model": settings.groq_model,
        "embedding_model": settings.embedding_model,
        "system_messages": [
            message for message in messages
            if message["role"] == "system"
        ],
        "options": options,
        "cache_version": 2,
    })

    request_hash = sha256({
        "context": context_hash,
        "prompt": prompt,
    })

    result = CacheLookup(
        context_hash=context_hash,
        request_hash=request_hash,
        prompt=prompt,
    )

    try:
        exact = await db.fetchrow(
            """
            UPDATE semantic_cache
            SET hit_count = hit_count + 1

            WHERE team_id = $1
              AND request_hash = $2
              AND expires_at > NOW()

            RETURNING response
            """,
            team["id"],
            request_hash,
        )

        if exact:
            result.response = exact["response"]
            result.similarity = 1.0
            result.match_type = "exact"
            result.status = "hit"

            await record_metric(db, team["id"], "hit")

            return result

        embedding = await create_embedding(embedding_text(prompt))

        result.embedding = vector_string(embedding)

        candidates = await db.fetch(
            """
            SELECT id, prompt_text, response,
                   1 - (
                       embedding <=> ($3::text)::vector
                   ) AS similarity

            FROM semantic_cache

            WHERE team_id = $1
              AND context_hash = $2
              AND expires_at > NOW()
              AND embedding IS NOT NULL

            ORDER BY embedding <=> ($3::text)::vector
            LIMIT 8
            """,
            team["id"],
            context_hash,
            result.embedding,
        )

        for candidate in candidates:

            similarity = float(candidate["similarity"])

            best_similarity = result.similarity

            if (
                best_similarity is None
                or similarity > best_similarity
            ):
                result.similarity = similarity


            if (
                similarity >= team["cache_threshold"]
                and safe_similarity(
                    prompt,
                    candidate["prompt_text"],
                )
            ):
                await db.execute(
                    """
                    UPDATE semantic_cache
                    SET hit_count = hit_count + 1
                    WHERE id = $1
                      AND team_id = $2
                    """,
                    candidate["id"],
                    team["id"],
                )

                result.response = candidate["response"]
                result.similarity = similarity
                result.match_type = "semantic"
                result.status = "hit"

                await record_metric(
                    db,
                    team["id"],
                    "hit",
                )

                return result

        await record_metric(
            db,
            team["id"],
            "miss",
        )

    except Exception:
        result.status = "error"

        await record_metric(
            db,
            team["id"],
            "error",
        )

    return result



async def store(db, team, result, response, model):

    if not result.embedding or result.status != "miss":
        return "skipped_missing_embedding"

    choices = response.get("choices", [])

    if len(choices) != 1:
        return "skipped_multiple_choices"

    choice = choices[0]
    message = choice.get("message", {})

    if choice.get("finish_reason") != "stop":
        return "skipped_incomplete_response"

    if message.get("tool_calls"):
        return "skipped_tool_calls"

    if not isinstance(message.get("content"), str):
        return "skipped_non_text"

    if not message["content"].strip():
        return "skipped_empty_response"

    cached = {
        "object": "chat.completion",
        "model": model,
        "choices": [{
            "index": 0,
            "message": {
                "role": "assistant",
                "content": message["content"],
            },
            "finish_reason": "stop",
        }],
    }

    cached, pii_count = sanitize(cached)

    if pii_count:
        return "skipped_sensitive_content"

    try:
        await db.execute(
            """
            INSERT INTO semantic_cache (
                team_id,
                request_hash,
                context_hash,
                prompt_text,
                embedding,
                response,
                model,
                expires_at
            )
            VALUES (
                $1, $2, $3, $4,
                ($5::text)::vector,
                $6, $7,
                NOW() + make_interval(
                    secs => $8::double precision
                )
            )
            ON CONFLICT (team_id, request_hash)
            DO UPDATE SET
                embedding = EXCLUDED.embedding,
                response = EXCLUDED.response,
                context_hash = EXCLUDED.context_hash,
                prompt_text = EXCLUDED.prompt_text,
                model = EXCLUDED.model,
                expires_at = EXCLUDED.expires_at
            """,
            team["id"],
            result.request_hash,
            result.context_hash,
            result.prompt,
            result.embedding,
            cached,
            model,
            float(team["cache_ttl"]),
        )

        return "stored"

    except Exception as exc:

        import logging

        logging.getLogger("tomato.cache").warning(
            "Cache write failed: %s",
            type(exc).__name__,
        )

        await record_metric(
            db,
            team["id"],
            "error",
        )

        return "error"


def cached_response(payload):
    return {
        **payload,
        "id": "chatcmpl-cache-" + uuid.uuid4().hex,
        "created": int(time.time()),
        "usage": {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        },
    }