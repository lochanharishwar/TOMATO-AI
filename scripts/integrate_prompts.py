from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

path = ROOT / "backend/gateway/router.py"

source = path.read_text(encoding="utf-8")

if "from backend.prompts.service import resolve_prompt" not in source:

    source = (
        "from backend.prompts.service import resolve_prompt\n"
        + source
    )

if "await resolve_prompt(" not in source:

    old = """    messages, options, pii_count = enforce_guardrails(
        body.messages,
        body.provider_options(),
        team,
    )"""

    new = """    raw_messages, prompt_options, prompt_headers = (
        await resolve_prompt(
            request,
            team,
            body.messages,
        )
    )

    messages, options, pii_count = enforce_guardrails(
        raw_messages,
        {
            **body.provider_options(),
            **prompt_options,
        },
        team,
    )"""

    if old not in source:
        raise RuntimeError("Gateway guardrails integration not found")

    source = source.replace(old,new,1)

    source = source.replace(
        "**rate_headers,",
        "**rate_headers, **prompt_headers,",
    )

path.write_text(source, encoding="utf-8")

print("Prompt registry connected to gateway.")

path = ROOT / "backend/main.py"

source = path.read_text(encoding="utf-8")

if "attach_worker(app)" not in source:

    source += """

from backend.prompts.router import router as prompts_router
from backend.evaluations.router import router as evaluations_router
from backend.evaluations.worker import attach_worker

app.include_router(prompts_router)
app.include_router(evaluations_router)
attach_worker(app)
"""

headers = [
    "X-Tomato-Prompt-ID",
    "X-Tomato-Prompt-Version",
    "X-Tomato-Prompt-Version-ID",
    "X-Tomato-Prompt-Variables",
]

for header in headers:

    if f'"{header}",' not in source:

        source = source.replace(
            '"X-Tomato-Fallback-Count",',
            '"X-Tomato-Fallback-Count",\n'
            f'        "{header}",',
        )

path.write_text(source, encoding="utf-8")

print("Prompt and evaluation APIs registered.")
print("Background evaluation worker registered.")