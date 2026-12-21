-- Sliding-window logs, checked and recorded together: either every limit records or none does.
-- KEYS: one sorted set per limit, holding the time of each accepted request.
-- ARGV: cost, unique id, then capacity and window (microseconds) per limit.
-- Returns {denied index or 0, then per limit: requests left, us until cost fits, us until empty}.
local time = redis.call('TIME')
local now = time[1] * 1000000 + time[2]
local cost = tonumber(ARGV[1])
local used, denied = {}, 0

for i, key in ipairs(KEYS) do
  local capacity, window = tonumber(ARGV[2 * i + 1]), tonumber(ARGV[2 * i + 2])
  redis.call('ZREMRANGEBYSCORE', key, '-inf', string.format('(%.0f', now - window))
  used[i] = redis.call('ZCARD', key)
  if used[i] + cost > capacity and denied == 0 then denied = i end
end

local result = {denied}
for i, key in ipairs(KEYS) do
  local capacity, window = tonumber(ARGV[2 * i + 1]), tonumber(ARGV[2 * i + 2])
  if denied == 0 and cost > 0 then
    for n = 1, cost do
      redis.call('ZADD', key, string.format('%.0f', now), ARGV[2] .. ':' .. n)
    end
    redis.call('PEXPIRE', key, math.ceil(window / 1000) + 1)
    used[i] = used[i] + cost
  end
  local wait, excess = 0, used[i] + cost - capacity
  if denied > 0 and excess > 0 then
    -- The request fits once the oldest `excess` entries have left the window.
    wait = redis.call('ZRANGE', key, excess - 1, excess - 1, 'WITHSCORES')[2] + window - now
  end
  local newest = redis.call('ZRANGE', key, -1, -1, 'WITHSCORES')[2]
  table.insert(result, math.max(0, capacity - used[i]))
  table.insert(result, wait)
  table.insert(result, newest and (newest + window - now) or 0)
end
return result
