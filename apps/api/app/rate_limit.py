import math
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import redis
from contracts.models.api import ApiErrorBody
from fastapi import Request

from app.errors import ApiFailure
from app.settings import Settings

HOUR = 3600
GPU_LEASE_S = 15 * 60
GPU_KEY = "rl:gpu:leases"

# Removes expired leases first, so slots held by crashed workers come back.
ACQUIRE_LEASE = """
local time = redis.call('TIME')
local now = tonumber(time[1])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then return 0 end
redis.call('ZADD', KEYS[1], now + tonumber(ARGV[2]), ARGV[3])
return 1
"""


@dataclass(frozen=True)
class Limit:
    """At most `capacity` requests in any period of `window_s` seconds."""

    scope: str
    key: str
    capacity: int
    window_s: float


@dataclass(frozen=True)
class Decision:
    """State of the limit that denied the request, or of the one closest to doing so."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_s: int
    reset_s: int

    def headers(self) -> dict[str, str]:
        return {
            "RateLimit-Limit": str(self.limit),
            "RateLimit-Remaining": str(self.remaining),
            "RateLimit-Reset": str(self.reset_s),
        }

    def denial(self) -> ApiFailure:
        body = ApiErrorBody(
            code="rate_limited", message="Too many requests.", retry_after_s=self.retry_after_s
        )
        return ApiFailure(429, body)


class RateLimiter:
    def __init__(self, client: redis.Redis, settings: Settings) -> None:
        self.client = client
        self.settings = settings
        script = Path(__file__).with_suffix(".lua").read_text(encoding="utf-8")
        self._take = client.register_script(script)
        self._acquire = client.register_script(ACQUIRE_LEASE)

    def ip_posts(self, ip: str) -> Limit:
        return Limit("ip_post", ip, self.settings.rl_ip_post_per_min, 60)

    def new_run(self, ip: str, learner: str) -> list[Limit]:
        settings = self.settings
        return [
            Limit("ip_runs", ip, settings.rl_ip_runs_per_hour, HOUR),
            Limit("learner_runs_hour", learner, settings.rl_runs_per_hour, HOUR),
            Limit("learner_runs_day", learner, settings.rl_runs_per_day, 24 * HOUR),
        ]

    def answers(self, learner: str) -> Limit:
        return Limit("learner_answers", learner, self.settings.rl_answers_per_hour, HOUR)

    def runtime_sims(self, learner: str) -> Limit:
        return Limit("learner_sims", learner, self.settings.rl_runtime_sims_per_hour, HOUR)

    def take(self, *limits: Limit, cost: int = 1) -> Decision:
        """Record `cost` requests in every limit, or in none. A cost of 0 only reads them."""
        keys = [f"rl:{limit.scope}:{limit.key}" for limit in limits]
        args: list[Any] = [cost, secrets.token_hex(8)]
        for limit in limits:
            args += [limit.capacity, int(limit.window_s * 1_000_000)]
        denied, *numbers = self._take(keys=keys, args=args)
        states = [numbers[i : i + 3] for i in range(0, len(numbers), 3)]
        if denied:
            index = denied - 1
        else:
            index = min(range(len(states)), key=lambda i: states[i][0])
        remaining, retry_us, reset_us = states[index]
        return Decision(
            allowed=not denied,
            limit=limits[index].capacity,
            remaining=remaining,
            retry_after_s=math.ceil(retry_us / 1_000_000),
            reset_s=math.ceil(reset_us / 1_000_000),
        )

    def enforce(self, request: Request, *limits: Limit) -> None:
        """Record one request or fail with 429. The middleware puts the outcome in the headers."""
        decision = self.take(*limits)
        request.state.rate_limit = decision
        if not decision.allowed:
            raise decision.denial()

    def acquire_gpu(self) -> str | None:
        """Lease one GPU slot, or return None when all are taken: the job then stays queued."""
        lease = secrets.token_hex(16)
        args: list[Any] = [self.settings.gpu_concurrency, GPU_LEASE_S, lease]
        return lease if self._acquire(keys=[GPU_KEY], args=args) else None

    def release_gpu(self, lease: str) -> None:
        self.client.zrem(GPU_KEY, lease)
