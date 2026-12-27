from pathlib import Path

path = (
    Path(__file__).resolve().parents[1]
    / "backend/main.py"
)

source = path.read_text(encoding="utf-8")

if "app.include_router(agent_router)" not in source:

    source += """

from backend.agents.router import router as agent_router

app.include_router(agent_router)
"""

    path.write_text(source,encoding="utf-8")

print("Refund agent API registered.")