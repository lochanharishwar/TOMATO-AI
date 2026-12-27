from pathlib import Path
import re

from backend.main import app

root = Path(__file__).resolve().parents[1]

layout = root / "frontend/src/components/Layout.tsx"
app_file = root / "frontend/src/App.tsx"

layout_source = layout.read_text(encoding="utf-8-sig")
app_source = app_file.read_text(encoding="utf-8-sig")

match = re.search(
    r"\{[^{}]*label\s*:\s*['\"]Documentation['\"][^{}]*\}",
    layout_source,
)

if not match:
    raise RuntimeError("Documentation navigation not found")

entry = match.group(0)

path_match = re.search(
    r"path\s*:\s*['\"]([^'\"]+)['\"]",
    entry,
)

if not path_match:
    raise RuntimeError("Documentation path not found")

route = path_match.group(1)

layout_source = layout_source.replace(
    entry,
    re.sub(r"ready:\s*false", "ready: true", entry),
)

if "import Documentation from" not in app_source:

    if "</Routes>" not in app_source:
        raise RuntimeError("React routes not found")

    app_source = (
        "import Documentation from './pages/Documentation'\n"
        + app_source
    )

    app_source = app_source.replace(
        "</Routes>",
        f'<Route path="{route}" element={{<Documentation />}} />\n'
        "        </Routes>",
        1,
    )

layout.write_text(layout_source, encoding="utf-8")
app_file.write_text(app_source, encoding="utf-8")

spec = app.openapi()

operations = sum(
    len(methods)
    for methods in spec["paths"].values()
)

print("Documentation page registered:", route)
print("OpenAPI operations:", operations)

pending = re.findall(
    r"ready:\s*false",
    layout_source,
)

print("Pending navigation entries:", len(pending))

if pending:
    raise RuntimeError("One or more navigation pages remain disabled")