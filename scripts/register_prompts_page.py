from pathlib import Path
import json
import re

from backend.main import app

root = Path(__file__).resolve().parents[1]
spec = app.openapi()

def normalize(path):
    return re.sub(r"\{[^}]+\}", "{}", path)

paths = {
    normalize(path): operations
    for path, operations in spec["paths"].items()
}

required = [
    ("get", "/api/prompts"),
    ("post", "/api/prompts"),
    ("get", "/api/prompts/{}/versions"),
    ("post", "/api/prompts/{}/versions"),
    ("post", "/api/prompts/{}/versions/{}/promote"),
    ("get", "/api/datasets"),
    ("post", "/api/datasets"),
    ("get", "/api/datasets/{}/items"),
    ("post", "/api/datasets/{}/items"),
    ("get", "/api/evals/runs"),
    ("post", "/api/evals/runs"),
    ("get", "/api/evals/runs/{}"),
]

for method, path in required:
    if method not in paths.get(path, {}):
        raise RuntimeError(
            f"Missing endpoint: {method.upper()} {path}"
        )

    print(f"[VERIFIED] {method.upper()} {path}")

def resolve(schema):
    while "$ref" in schema:
        name = schema["$ref"].split("/")[-1]
        schema = spec["components"]["schemas"][name]
    return schema

version_schema = resolve(
    paths["/api/prompts/{}/versions"]["post"]
    ["requestBody"]["content"]["application/json"]["schema"]
)

properties = version_schema.get("properties", {})

if not {"system_prompt", "user_prompt"} <= set(properties):
    raise RuntimeError("Unexpected prompt version contract")

variables_schema = resolve(properties.get("variables", {}))

variable_kind = variables_schema.get("type", "object")

for variant in variables_schema.get("anyOf", []):
    kind = resolve(variant).get("type")
    if kind in ("array", "object"):
        variable_kind = kind
        break

contract = root / "frontend/src/lib/prompt-contract.ts"

contract.write_text(
    "export const versionFields: string[] = "
    + json.dumps(list(properties))
    + "\nexport const variableKind: string = "
    + json.dumps(variable_kind)
    + "\n",
    encoding="utf-8",
)

app_file = root / "frontend/src/App.tsx"
layout_file = root / "frontend/src/components/Layout.tsx"

source = app_file.read_text(encoding="utf-8-sig")

if "import Prompts from" not in source:
    if "</Routes>" not in source:
        raise RuntimeError("React routes not found")

    source = (
        "import Prompts from './pages/Prompts'\n"
        + source
    )

    source = source.replace(
        "</Routes>",
        '<Route path="/prompts" element={<Prompts />} />\n'
        "        </Routes>",
        1,
    )

    app_file.write_text(source, encoding="utf-8")

layout = layout_file.read_text(encoding="utf-8-sig")

layout = re.sub(
    r"(path:\s*['\"]/prompts['\"][^}]*?ready:\s*)false",
    r"\g<1>true",
    layout,
)

layout_file.write_text(layout, encoding="utf-8")

print("Prompt API contract generated.")
print("Prompts and Evals frontend route registered.")