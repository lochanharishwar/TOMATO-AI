from pathlib import Path

from dotenv import set_key

root = Path(__file__).resolve().parents[1]
path = root / "backend" / "main.py"

source = path.read_text(encoding="utf-8")

imports = (
    "from backend.gateway.router import router as gateway_router\n"
    "from backend.control_plane.teams import router as teams_router\n"
)

if "from backend.gateway.router import" not in source:
    source = imports + "\n" + source

registration = (
    "app.include_router(auth_router)\n"
    "app.include_router(gateway_router)\n"
    "app.include_router(teams_router)"
)

if "app.include_router(gateway_router)" not in source:
    source = source.replace(
        "app.include_router(auth_router)",
        registration,
    )

if '"X-Tomato-Provider",' not in source:
    source = source.replace(
        '"X-Response-Start-Ms",',
        '"X-Response-Start-Ms",\n'
        '        "X-Tomato-Provider",\n'
        '        "X-Tomato-Fallback-Count",',
    )

path.write_text(source, encoding="utf-8")

# Enable the required evaluator hooks for local development.
for name in ("ENABLE_EVAL_HOOKS", "ENABLE_CHAOS_TESTING"):
    set_key(
        str(root / ".env"),
        name,
        "true",
        quote_mode="never",
    )

print("Gateway and control-plane routes registered.")