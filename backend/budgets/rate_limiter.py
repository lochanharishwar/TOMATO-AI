from fastapi import HTTPException


RATE_LIMIT_SCRIPT = """
local clock = redis.call('TIME')

local now = tonumber(clock[1]) * 1000
          + math.floor(tonumber(clock[2]) / 1000)

local window = 60000
local maximum = tonumber(ARGV[1])

redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)

local count = redis.call('ZCARD', KEYS[1])

if count >= maximum then
    local oldest = redis.call(
        'ZRANGE', KEYS[1], 0, 0, 'WITHSCORES'
    )

    local retry = math.ceil(
        (tonumber(oldest[2]) + window - now) / 1000
    )

    return {0, 0, math.max(1, retry)}
end

redis.call('ZADD', KEYS[1], now, ARGV[2])
redis.call('PEXPIRE', KEYS[1], 61000)

return {1, maximum - count - 1, 0}
"""


async def enforce_rate_limit(request, team):
    key = f'tomato:rate:{team["api_key_id"]}'

    try:
        result = await request.app.state.redis.eval(
            RATE_LIMIT_SCRIPT,
            1,
            key,
            team["rpm_limit"],
            request.state.request_id,
        )

    except Exception:
        raise HTTPException(
            503,
            "Rate limit service unavailable",
        ) from None

    allowed, remaining, retry_after = map(int, result)

    if not allowed:
        raise HTTPException(
            429,
            "API key request rate limit exceeded",
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Limit": str(team["rpm_limit"]),
            },
        )

    return {
        "X-RateLimit-Limit": str(team["rpm_limit"]),
        "X-RateLimit-Remaining": str(remaining),
    }