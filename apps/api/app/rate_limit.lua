-- Token buckets, checked and decremented together: either every bucket pays or none does.
-- KEYS: one per bucket. ARGV: cost, then capacity and window (ms) per bucket.
-- Returns {denied index or 0, then per bucket: whole tokens left, ms until cost fits, ms until full}.
local time = redis.call('TIME')
local now = time[1] * 1000 + math.floor(time[2] / 1000)
local cost = tonumber(ARGV[1])
local levels, denied = {}, 0

for i, key in ipairs(KEYS) do
  local capacity, window = tonumber(ARGV[2 * i]), tonumber(ARGV[2 * i + 1])
  local saved = redis.call('HMGET', key, 'tokens', 'at')
  local tokens = capacity
  if saved[1] then
    local elapsed = math.max(0, now - tonumber(saved[2]))
    tokens = math.min(capacity, tonumber(saved[1]) + elapsed * capacity / window)
  end
  levels[i] = tokens
  if tokens < cost and denied == 0 then denied = i end
end

local result = {denied}
for i, key in ipairs(KEYS) do
  local capacity, window = tonumber(ARGV[2 * i]), tonumber(ARGV[2 * i + 1])
  if denied == 0 and cost > 0 then
    levels[i] = levels[i] - cost
    redis.call('HSET', key, 'tokens', tostring(levels[i]), 'at', now)
    redis.call('PEXPIRE', key, window)
  end
  table.insert(result, math.floor(levels[i]))
  table.insert(result, math.ceil(math.max(0, cost - levels[i]) * window / capacity))
  table.insert(result, math.ceil((capacity - levels[i]) * window / capacity))
end
return result
