"""Section 12.1, row by row, against real Redis. Per-run rows belong to Phase 3."""

from concurrent.futures import ThreadPoolExecutor

import pytest
import redis
from app import rate_limit
from app.deps import sha256
from app.rate_limit import HOUR, Limit, RateLimiter

from tests.conftest import ClientFactory, pass_time
from tests.unit.test_settings import load


@pytest.fixture
def limiter(redis_client: redis.Redis) -> RateLimiter:
    assert redis_client.info("server")["redis_version"].startswith("7.")
    return RateLimiter(redis_client, load())


def test_limit_is_atomic_under_concurrency(limiter: RateLimiter) -> None:
    limit = Limit("test", "shared", 5, 3600)
    with ThreadPoolExecutor(20) as pool:
        decisions = list(pool.map(lambda _: limiter.take(limit), range(60)))
    assert sum(decision.allowed for decision in decisions) == 5


def test_limits_are_exact_in_any_rolling_window(
    limiter: RateLimiter, redis_client: redis.Redis
) -> None:
    ip_runs, learner_hour, learner_day = limiter.new_run("ip", "learner")
    limits = {
        "ip_runs": (ip_runs, 20, HOUR),
        "learner_runs_hour": (learner_hour, 5, HOUR),
        "learner_sims": (limiter.runtime_sims("learner"), 3, HOUR),
        "learner_answers": (limiter.answers("learner"), 10, HOUR),
        "learner_runs_day": (learner_day, 20, 24 * HOUR),
        "ip_post": (limiter.ip_posts("ip"), 30, 60),
    }
    for name, (limit, capacity, window) in limits.items():
        redis_client.flushdb()
        # Spread over almost the whole window, where a token bucket would have refilled.
        step = 0.9 * window / capacity
        for _ in range(capacity):
            assert limiter.take(limit).allowed, name
            pass_time(redis_client, step)
        denied = limiter.take(limit)
        assert (denied.allowed, denied.limit, denied.remaining) == (False, capacity, 0), name
        assert 0 < denied.retry_after_s <= 0.1 * window + 1, name

        pass_time(redis_client, 0.1 * window)  # only the oldest request leaves the window
        assert [limiter.take(limit).allowed for _ in range(2)] == [True, False], name


def test_denied_request_is_not_recorded_in_the_other_limits(limiter: RateLimiter) -> None:
    roomy, tight = Limit("test", "roomy", 10, 3600), Limit("test", "tight", 1, 3600)
    assert limiter.take(roomy, tight).allowed
    denied = limiter.take(roomy, tight)
    assert (denied.allowed, denied.limit, denied.remaining) == (False, 1, 0)
    assert 3590 < denied.retry_after_s <= 3600
    assert limiter.take(roomy, cost=0).remaining == 9


def test_logs_expire(limiter: RateLimiter, redis_client: redis.Redis) -> None:
    limiter.take(Limit("test", "expiry", 5, 60))
    assert 0 < redis_client.pttl("rl:test:expiry") <= 60_001


def test_row_learner_runtime_simulations_per_hour(limiter: RateLimiter) -> None:
    allowed = [limiter.take(limiter.runtime_sims("learner")).allowed for _ in range(4)]
    assert allowed == [True, True, True, False]


def test_row_global_gpu_jobs_in_flight(
    limiter: RateLimiter, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ThreadPoolExecutor(12) as pool:
        leases = [lease for lease in pool.map(lambda _: limiter.acquire_gpu(), range(12)) if lease]
    assert len(leases) == 4
    limiter.release_gpu(leases[0])
    assert limiter.acquire_gpu()
    assert limiter.acquire_gpu() is None

    limiter.client.delete(rate_limit.GPU_KEY)
    monkeypatch.setattr(rate_limit, "GPU_LEASE_S", 0)  # every holder crashed long ago
    assert all(limiter.acquire_gpu() for _ in range(8))


def test_row_ip_posts_per_minute(make_client: ClientFactory, redis_client: redis.Redis) -> None:
    client = make_client()
    first = client.post("/v1/learners")
    assert (first.headers["RateLimit-Limit"], first.headers["RateLimit-Remaining"]) == ("30", "29")
    limiter = RateLimiter(redis_client, load())
    limiter.take(limiter.ip_posts(sha256("testclient")), cost=29)
    denied = client.post("/v1/learners")
    error = denied.json()["error"]
    assert (denied.status_code, error["code"]) == (429, "rate_limited")
    assert denied.headers["Retry-After"] == str(error["retry_after_s"])
    assert denied.headers["RateLimit-Remaining"] == "0"
    assert client.get("/v1/health").status_code == 200  # reads are not limited
    assert not [key for key in redis_client.scan_iter("rl:*") if "testclient" in key]
