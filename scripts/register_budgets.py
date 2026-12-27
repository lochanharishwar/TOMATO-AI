from pathlib import Path

path = (
    Path(__file__).resolve().parents[1]
    / "backend"
    / "main.py"
)

source = path.read_text(encoding="utf-8")

if "from backend.budgets.router import" not in source:
    source = (
        "from backend.budgets.router import router as budgets_router\n"
        + source
    )

if "app.include_router(budgets_router)" not in source:
    source = source.replace(
        "app.include_router(teams_router)",
        "app.include_router(teams_router)\n"
        "app.include_router(budgets_router)",
    )

headers = [
    "X-RateLimit-Limit",
    "X-RateLimit-Remaining",
    "X-Tomato-Accounting",
    "X-Tomato-Cost-INR",
    "X-Tomato-Total-Tokens",
    "Retry-After",
]

for header in headers:
    if f'"{header}",' not in source:
        source = source.replace(
            '"X-Tomato-Fallback-Count",',
            '"X-Tomato-Fallback-Count",\n'
            f'        "{header}",',
        )

path.write_text(source, encoding="utf-8")

print("Budget and usage endpoints registered.")