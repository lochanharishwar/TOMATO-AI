import json
import re
import unicodedata

from fastapi import HTTPException


PII_PATTERNS = {
    "EMAIL": re.compile(
        r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
    ),

    "AADHAAR": re.compile(
        r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"
    ),

    "PAN": re.compile(
        r"(?i)\b[A-Z]{5}\d{4}[A-Z]\b"
    ),

    "PHONE": re.compile(
        r"(?<!\d)(?:\+?91[\s-]?)?\d{5}[\s-]?\d{5}(?!\d)"
    ),
}


def redact_text(text):
    count = 0

    for category, pattern in PII_PATTERNS.items():
        text, detected = pattern.subn(
            f"[{category}_REDACTED]",
            text,
        )

        count += detected

    return text, count


def sanitize(value):
    if isinstance(value, str):
        return redact_text(value)

    if isinstance(value, list):
        cleaned = []
        count = 0

        for entry in value:
            item, detected = sanitize(entry)

            cleaned.append(item)
            count += detected

        return cleaned, count

    if isinstance(value, dict):
        cleaned = {}
        count = 0

        for key, entry in value.items():

            _, key_matches = redact_text(str(key))

            if key_matches:
                raise HTTPException(
                    400,
                    "Sensitive information found in a field name",
                )

            item, detected = sanitize(entry)

            cleaned[key] = item
            count += detected

        return cleaned, count

    return value, 0


def normalize(text):
    return re.sub(
        r"\s+",
        " ",
        unicodedata.normalize("NFKC", text).casefold(),
    ).strip()


def check_blocked_topics(messages, blocked_topics):
    text = normalize(
        json.dumps(messages, ensure_ascii=False)
    )

    for topic in blocked_topics or []:
        word = normalize(str(topic))

        if not word:
            continue

        expression = (
            r"(?<!\w)"
            + re.escape(word)
            + r"(?!\w)"
        )

        if re.search(expression, text):
            raise HTTPException(
                403,
                "Request violates the team's blocked-topics policy",
            )


def enforce_guardrails(messages, options, team):

    check_blocked_topics(
        messages,
        team.get("blocked_topics", []),
    )

    # Baseline PII protection is mandatory.
    safe_messages, message_count = sanitize(messages)

    safe_options, options_count = sanitize(options)

    # Avoid silently modifying a client's JSON schema.
    if options.get("response_format") != safe_options.get("response_format"):
        raise HTTPException(
            400,
            "Sensitive information is not allowed inside a response schema",
        )

    return (
        safe_messages,
        safe_options,
        message_count + options_count,
    )