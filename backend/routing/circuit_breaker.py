ACQUIRE_SCRIPT = """
local now_parts = redis.call('TIME')
local now = tonumber(now_parts[1]) * 1000
          + math.floor(tonumber(now_parts[2]) / 1000)

local state = redis.call('HGET', KEYS[1], 'state') or 'closed'
local epoch = tonumber(redis.call('HGET', KEYS[1], 'epoch') or '0')

if state == 'open' then
    local until_ms = tonumber(
        redis.call('HGET', KEYS[1], 'until_ms') or '0'
    )

    if now < until_ms then
        return -1
    end

    epoch = epoch + 1

    redis.call('HSET', KEYS[1],
        'state', 'half_open',
        'epoch', epoch,
        'probe_until', now + tonumber(ARGV[1])
    )

elseif state == 'half_open' then
    local probe_until = tonumber(
        redis.call('HGET', KEYS[1], 'probe_until') or '0'
    )

    if now < probe_until then
        return -1
    end

    epoch = epoch + 1

    redis.call('HSET', KEYS[1],
        'epoch', epoch,
        'probe_until', now + tonumber(ARGV[1])
    )

else
    redis.call('HSET', KEYS[1],
        'state', 'closed',
        'epoch', epoch
    )
end

redis.call('EXPIRE', KEYS[1], 86400)

return epoch
"""


REPORT_SCRIPT = """
local epoch = tonumber(redis.call('HGET', KEYS[1], 'epoch') or '-1')

if epoch ~= tonumber(ARGV[1]) then
    return 0
end

local state = redis.call('HGET', KEYS[1], 'state') or 'closed'

if ARGV[2] == 'success' then
    if state == 'half_open' then
        epoch = epoch + 1
    end

    redis.call('HSET', KEYS[1],
        'state', 'closed',
        'failures', 0,
        'epoch', epoch
    )

else
    local failures = redis.call('HINCRBY', KEYS[1], 'failures', 1)

    if state == 'half_open' or failures >= tonumber(ARGV[3]) then
        local now_parts = redis.call('TIME')
        local now = tonumber(now_parts[1]) * 1000
                  + math.floor(tonumber(now_parts[2]) / 1000)

        redis.call('HSET', KEYS[1],
            'state', 'open',
            'until_ms', now + tonumber(ARGV[4]),
            'epoch', epoch + 1
        )
    end
end

redis.call('EXPIRE', KEYS[1], 86400)

return 1
"""


class CircuitBreaker:
    def __init__(self, redis, provider, threshold=3, cooldown=30):
        self.redis = redis
        self.key = f"tomato:circuit:{provider}"
        self.threshold = threshold
        self.cooldown = cooldown

    async def acquire(self, timeout=30):
        return int(await self.redis.eval(
            ACQUIRE_SCRIPT,
            1,
            self.key,
            int((timeout + 5) * 1000),
        ))

    async def report(self, permit, success):
        await self.redis.eval(
            REPORT_SCRIPT,
            1,
            self.key,
            permit,
            "success" if success else "failure",
            self.threshold,
            int(self.cooldown * 1000),
        )

    async def status(self):
        data = await self.redis.hgetall(self.key)

        return {
            "state": data.get("state", "closed"),
            "failures": int(data.get("failures", 0)),
        }