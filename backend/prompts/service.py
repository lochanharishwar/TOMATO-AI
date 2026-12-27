import json
import re

from uuid import UUID
from fastapi import HTTPException

VARIABLE = re.compile(
    r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}"
)


def variable_names(*templates):

    return sorted({
        match
        for template in templates
        for match in VARIABLE.findall(template or "")
    })


def render_template(template, variables):

    required = set(VARIABLE.findall(template or ""))

    missing = required - variables.keys()

    if missing:
        raise ValueError(
            "Missing variables: " + ", ".join(sorted(missing))
        )

    def substitute(match):

        value = variables[match.group(1)]

        if isinstance(value, str):
            return value

        return json.dumps(value, ensure_ascii=False)

    return VARIABLE.sub(substitute, template or "")


def render_messages(version, variables):

    required = set(variable_names(
        version["system_prompt"],
        version["user_prompt"],
    ))

    if required != set(variables):
        raise ValueError(
            "Provided variables must match template variables"
        )

    messages = []

    for role, field in [
        ("system", "system_prompt"),
        ("user", "user_prompt"),
    ]:

        content = render_template(
            version[field],
            variables,
        )

        if content.strip():
            messages.append({
                "role": role,
                "content": content,
            })

    return messages


async def resolve_prompt(request, team, messages):

    prompt_id = request.headers.get("X-Tomato-Prompt-ID")

    if not prompt_id:
        return messages, {}, {}

    try:

        prompt_id = UUID(prompt_id)

        version_number = request.headers.get(
            "X-Tomato-Prompt-Version"
        )

        version_number = (
            int(version_number)
            if version_number
            else None
        )

        raw_variables = request.headers.get(
            "X-Tomato-Prompt-Variables", "{}"
        )

        if len(raw_variables) > 8000:
            raise ValueError()

        variables = json.loads(raw_variables)

        if not isinstance(variables, dict):
            raise ValueError()

    except (ValueError, TypeError):

        raise HTTPException(
            400,
            "Invalid prompt registry parameters",
        ) from None

    version = await request.app.state.db.fetchrow(
        """
        SELECT v.*
        FROM prompt_versions v
        JOIN prompts p ON p.id = v.prompt_id
        WHERE p.id = $1
          AND p.team_id = $2
          AND (
              ($3::integer IS NULL
                AND v.status = 'production')
              OR v.version = $3
          )
        """,
        prompt_id,
        team["id"],
        version_number,
    )

    if version is None:
        raise HTTPException(404, "Prompt version not found")

    try:
        rendered = render_messages(version, variables)

    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None

    additional = [
        m for m in messages
        if m.get("content") != "" or m.get("tool_calls")
    ]

    request.state.prompt_version_id = str(version["id"])
    request.state.prompt_version = version["version"]

    return (
        rendered + additional,
        version["configuration"] or {},
        {
            "X-Tomato-Prompt-Version": str(
                version["version"]
            ),
            "X-Tomato-Prompt-Version-ID": str(
                version["id"]
            ),
        },
    )