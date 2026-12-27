from pathlib import Path
import re

from backend.main import app

root = Path(__file__).resolve().parents[1]

paths = app.openapi()["paths"]

required = [
    ("get", "/api/agent/orders"),
    ("get", "/api/agent/refunds"),
    ("get", "/api/agent/sessions"),
    ("post", "/api/agent/sessions"),
    ("get", "/api/agent/sessions/{session_id}"),
    ("post", "/api/agent/sessions/{session_id}/chat"),
]

for method, path in required:
    if method not in paths.get(path, {}):
        raise RuntimeError(f"Missing {method.upper()} {path}")

    print(f"[VERIFIED] {method.upper()} {path}")

layout = root / "frontend/src/components/Layout.tsx"
app_file = root / "frontend/src/App.tsx"

layout_source = layout.read_text(encoding="utf-8-sig")
app_source = app_file.read_text(encoding="utf-8-sig")

match = re.search(
    r"\{[^{}]*label\s*:\s*['\"]Refund Agent['\"][^{}]*\}",
    layout_source,
)

if not match:
    raise RuntimeError("Refund Agent navigation entry not found")

entry = match.group(0)

path_match = re.search(
    r"path\s*:\s*['\"]([^'\"]+)['\"]",
    entry,
)

if not path_match:
    raise RuntimeError("Refund Agent route not found")

route = path_match.group(1)

enabled_entry = re.sub(
    r"ready:\s*false",
    "ready: true",
    entry,
)

layout_source = layout_source.replace(entry, enabled_entry)

if "import RefundAgent from" not in app_source:

    if "</Routes>" not in app_source:
        raise RuntimeError("React Routes not found")

    app_source = (
        "import RefundAgent from './pages/RefundAgent'\n"
        + app_source
    )

    app_source = app_source.replace(
        "</Routes>",
        f'<Route path="{route}" element={{<RefundAgent />}} />\n'
        "        </Routes>",
        1,
    )

layout.write_text(layout_source, encoding="utf-8")
app_file.write_text(app_source, encoding="utf-8")

print("Refund Agent page registered at:", route)