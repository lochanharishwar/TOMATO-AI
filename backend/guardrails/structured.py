import json

from decimal import Decimal

from fastapi import HTTPException

from jsonschema import (
    Draft202012Validator,
    SchemaError,
    ValidationError,
)

from backend.budgets.accounting import normalize_usage
from backend.guardrails.policy import redact_text
from backend.routing.engine import execute


def inspect_references(value):
    if isinstance(value, dict):
        for key, entry in value.items():

            if key in ("$ref", "$dynamicRef"):

                if (
                    not isinstance(entry, str)
                    or not entry.startswith("#")
                ):
                    raise HTTPException(
                        400,
                        "External JSON schema references are not allowed",
                    )

            if key == "$id":
                raise HTTPException(
                    400,
                    "External schema identifiers are not supported",
                )

            inspect_references(entry)

    elif isinstance(value, list):
        for entry in value:
            inspect_references(entry)


def build_validator(response_format):
    if not response_format:
        return None

    kind = response_format.get("type")

    if kind == "text":
        return None

    if kind == "json_object":
        schema = {"type": "object"}

    elif kind == "json_schema":
        schema = response_format.get(
            "json_schema", {}
        ).get("schema")

        if not isinstance(schema, dict):
            raise HTTPException(
                400,
                "Missing JSON schema",
            )
    else:
        raise HTTPException(
            400,
            "Unsupported response format",
        )

    if len(json.dumps(schema)) > 16000:
        raise HTTPException(
            400,
            "JSON schema exceeds size limit",
        )

    inspect_references(schema)

    try:
        Draft202012Validator.check_schema(schema)

    except SchemaError:
        raise HTTPException(
            400,
            "Invalid JSON schema",
        ) from None

    return Draft202012Validator(schema)


def validate_output(content, validator):

    if not isinstance(content, str):
        return False

    def reject_constant(value):
        raise ValueError("Invalid JSON constant")

    try:
        parsed = json.loads(
            content,
            parse_constant=reject_constant,
        )

        validator.validate(parsed)

        return True

    except (
        ValueError,
        ValidationError,
        TypeError,
        RecursionError,
    ):
        return False


def extract_content(result):
    return (
        result.response
        .get("choices", [{}])[0]
        .get("message", {})
        .get("content")
    )


def combine_usage(first, second):

    usages = [
        normalize_usage(first.response.get("usage")),
        normalize_usage(second.response.get("usage")),
    ]

    if all(item is not None for item in usages):
        totals = {
            "prompt_tokens": sum(
                item["input_tokens"] for item in usages
            ),
            "completion_tokens": sum(
                item["output_tokens"] for item in usages
            ),
            "total_tokens": sum(
                item["total_tokens"] for item in usages
            ),
        }

        second.response["usage"] = totals

    if (
        first.accounting.get("status") == "accounted"
        and second.accounting.get("status") == "accounted"
    ):
        second.accounting = {
            "status": "accounted",
            "total_tokens": (
                first.accounting["total_tokens"]
                + second.accounting["total_tokens"]
            ),
            "cost_inr": (
                Decimal(first.accounting["cost_inr"])
                + Decimal(second.accounting["cost_inr"])
            ),
        }

    else:
        second.accounting = {"status": "uncertain"}


async def complete_structured(
    request,
    team,
    model,
    messages,
    options,
    validator,
    chaos_provider=None,
):
    instruction = (
        "Return only valid JSON matching this JSON schema. "
        "Do not include markdown or commentary.\n"
        + json.dumps(validator.schema, ensure_ascii=False)
    )

    prepared = [dict(message) for message in messages]

    if (
        prepared
        and prepared[0].get("role") == "system"
        and isinstance(prepared[0].get("content"), str)
    ):
        prepared[0]["content"] += "\n\n" + instruction

    else:
        prepared.insert(
            0,
            {
                "role": "system",
                "content": instruction,
            },
        )

    first = await execute(
        request=request,
        team=team,
        model=model,
        messages=prepared,
        options=options,
        stream=False,
        chaos_provider=chaos_provider,
    )

    content = extract_content(first)

    if validate_output(content, validator):
        return first, False

    previous_output, _ = redact_text(
        str(content or "")
    )

    # Exactly one repair attempt.
    repaired_messages = prepared + [
        {
            "role": "assistant",
            "content": previous_output,
        },
        {
            "role": "user",
            "content": (
                "Your previous response did not validate. "
                "Correct it and return only valid JSON "
                "matching the requested schema."
            ),
        },
    ]

    second = await execute(
        request=request,
        team=team,
        model=first.model,
        messages=repaired_messages,
        options=options,
        stream=False,
        chaos_provider=chaos_provider,
    )

    if not validate_output(
        extract_content(second),
        validator,
    ):
        raise HTTPException(
            502,
            "Model output failed JSON validation after one repair",
        )

    combine_usage(first, second)

    return second, True