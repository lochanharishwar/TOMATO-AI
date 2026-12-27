import asyncio

from decimal import Decimal
from pathlib import Path
from dotenv import dotenv_values, set_key

from backend.core.config import get_settings
from backend.database.connection import create_database_pool

ROOT = Path(__file__).resolve().parents[1]


async def main():
    settings = get_settings()

    config = dotenv_values(ROOT / ".env")

    # Fixed planning conversion, not a live currency quote.
    fx = Decimal(config.get("BUDGET_USD_TO_INR") or "100")

    if fx <= 0:
        raise ValueError("Invalid budget conversion rate")

    rates = {
        "gemini": (
            settings.gemini_model,
            Decimal("1.50"),
            Decimal("7.50"),
            "Conservative internal budget rate; "
            "Gemini 3.8 Flash January 2027 published reference",
        ),
        "groq": (
            settings.groq_model,
            Decimal("0.80"),
            Decimal("4.00"),
            "Groq Qwen 3.8 27B published standard token rates",
        ),
    }

    expected = {
        "gemini": "gemini-2.5-flash",
        "groq": "qwen/qwen3.8-27b",
    }

    for provider, values in rates.items():
        if values[0] != expected[provider]:
            raise RuntimeError(
                f"Pricing needs review for changed model: {provider}"
            )

    pool = await create_database_pool()

    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                for provider, values in rates.items():
                    model, input_usd, output_usd, basis = values

                    input_inr = input_usd * fx
                    output_inr = output_usd * fx

                    result = await conn.execute(
                        """
                        UPDATE providers
                        SET input_cost_per_million_inr = $1,
                            output_cost_per_million_inr = $2,
                            pricing_basis = $3,
                            pricing_updated_at = NOW()
                        WHERE name = $4 AND model = $5
                        """,
                        input_inr,
                        output_inr,
                        basis + f"; accounting USD/INR={fx}",
                        provider,
                        model,
                    )

                    if result != "UPDATE 1":
                        raise RuntimeError(
                            f"Provider configuration missing: {provider}"
                        )

                    print(
                        f"{provider}: INR {input_inr} input / "
                        f"INR {output_inr} output per million tokens"
                    )

    finally:
        await pool.close()

    set_key(
        str(ROOT / ".env"),
        "BUDGET_USD_TO_INR",
        str(fx),
        quote_mode="never",
    )

    set_key(
        str(ROOT / ".env.example"),
        "BUDGET_USD_TO_INR",
        "100",
        quote_mode="never",
    )

    print("Internal model pricing configured.")


if __name__ == "__main__":
    asyncio.run(main())