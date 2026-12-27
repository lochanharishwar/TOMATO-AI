from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
path = root / "frontend/src/App.tsx"

source = path.read_text(encoding="utf-8-sig")

if "lazy as lazyPage" in source:
    print("Route-based code splitting already installed.")
    raise SystemExit(0)

pages = [
    "Overview", "Gateway", "Prompts", "Traces",
    "RefundAgent", "Playground", "Documentation",
]

converted = []

for page in pages:

    default_pattern = (
        rf"(?m)^import\s+(\w+)\s+from\s+"
        rf"['\"](\./pages/{page})['\"][ \t]*;?[ \t]*$"
    )

    match = re.search(default_pattern, source)

    if match:
        variable, module = match.groups()

        source = source.replace(
            match.group(0),
            f"const {variable} = lazyPage(() => import('{module}'))",
            1,
        )

        converted.append(page)
        continue

    named_pattern = (
        rf"(?m)^import\s+\{{\s*(\w+)\s*\}}\s+from\s+"
        rf"['\"](\./pages/{page})['\"][ \t]*;?[ \t]*$"
    )

    match = re.search(named_pattern, source)

    if match:
        variable, module = match.groups()

        source = source.replace(
            match.group(0),
            f"const {variable} = lazyPage(() => "
            f"import('{module}').then(m => ({{default: m.{variable}}})))",
            1,
        )

        converted.append(page)

if "<Routes>" not in source or "</Routes>" not in source:
    raise RuntimeError("Route structure not recognized")

source = (
    "import { lazy as lazyPage, Suspense as PageSuspense } from 'react'\n"
    + source
)

source = source.replace(
    "<Routes>",
    '<PageSuspense fallback={<div style={{padding: 24}}>Loading page...</div>}>\n'
    "<Routes>",
    1,
)

source = source.replace(
    "</Routes>",
    "</Routes>\n</PageSuspense>",
    1,
)

if not converted:
    raise RuntimeError("No page imports were converted")

path.write_text(source, encoding="utf-8")

print("Pages converted to lazy imports:")

for page in converted:
    print(" -", page)