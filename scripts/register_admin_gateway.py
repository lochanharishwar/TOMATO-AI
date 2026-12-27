from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]

backend = root / "backend/main.py"
app = root / "frontend/src/App.tsx"
layout = root / "frontend/src/components/Layout.tsx"

main_source = backend.read_text(encoding="utf-8-sig")
app_source = app.read_text(encoding="utf-8-sig")
layout_source = layout.read_text(encoding="utf-8-sig")

if "app.include_router(admin_gateway_router)" not in main_source:
    main_source += (
        "\n\nfrom backend.control_plane.admin_gateway "
        "import router as admin_gateway_router\n"
        "app.include_router(admin_gateway_router)\n"
    )

if "import Gateway from" not in app_source:
    if "</Routes>" not in app_source:
        raise RuntimeError("React routes not found.")

    app_source = (
        "import Gateway from './pages/Gateway'\n"
        + app_source
    )

    app_source = app_source.replace(
        "</Routes>",
        '<Route path="/gateway" element={<Gateway />} />\n'
        "        </Routes>",
        1,
    )

pattern = (
    r"(path:\s*['\"]/gateway['\"]"
    r"[^}]*?ready:\s*)false"
)

layout_source = re.sub(
    pattern,
    r"\g<1>true",
    layout_source,
)

backend.write_text(main_source, encoding="utf-8")
app.write_text(app_source, encoding="utf-8")
layout.write_text(layout_source, encoding="utf-8")

print("Gateway administration APIs registered.")
print("Gateway and Teams page registered.")