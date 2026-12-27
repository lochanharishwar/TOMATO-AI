from backend.core.config import get_settings


async def select_routes(db, policy: str, requested_model: str):
    settings = get_settings()

    rows = await db.fetch(
        """
        SELECT *
        FROM providers
        WHERE enabled = TRUE AND model IS NOT NULL
        ORDER BY priority
        """
    )

    configured = {
        "gemini": bool(settings.gemini_api_key.get_secret_value()),
        "groq": bool(settings.groq_api_key.get_secret_value()),
    }

    routes = [
        dict(row)
        for row in rows
        if configured.get(row["name"], False)
    ]

    def cheapest(route):
        inputs = route["input_cost_per_million_inr"]
        outputs = route["output_cost_per_million_inr"]

        if inputs is None or outputs is None:
            return (1, route["priority"], route["priority"])

        return (0, float(inputs) + float(outputs), route["priority"])

    def fastest(route):
        latency = route["average_latency_ms"]

        return (
            latency is None,
            float(latency) if latency is not None else 0,
            route["priority"],
        )

    def quality(route):
        score = route["quality_score"]

        return (
            score is None,
            -float(score) if score is not None else 0,
            route["priority"],
        )

    sorter = {
        "cheapest": cheapest,
        "fastest": fastest,
        "quality": quality,
    }.get(policy, cheapest)

    routes.sort(key=sorter)

    explicit = [
        route for route in routes
        if requested_model in (
            route["name"],
            route["model"],
            f'{route["name"]}/{route["model"]}',
        )
    ]

    if explicit:
        primary = explicit[0]

        routes = [primary] + [
            route for route in routes
            if route["name"] != primary["name"]
        ]

    return routes