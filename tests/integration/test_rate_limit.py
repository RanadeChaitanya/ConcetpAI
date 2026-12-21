"""Section 12.1, row by row, against real Redis. Per-run rows belong to Phase 3."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
import redis
from app import rate_limit
from app.rate_limit import Bucket, RateLimiter

from tests.unit.test_settings import load


@pytest.fixture
def limiter(redis_client: redis.Redis) -> RateLimiter:
    assert redis_client.info("server")["redis_version"].startswith("7.")
    return RateLimiter(redis_client, load())


def test_bucket_is_atomic_under_concurrency(limiter: RateLimiter) -> None:
    bucket = Bucket("test", "shared", 5, 3600)
    with ThreadPoolExecutor(20) as pool:
        decisions = list(pool.map(lambda _: limiter.take(bucket), range(60)))
    assert sum(decision.allowed for decision in decisions) == 5


def test_bucket_refills_over_its_window(limiter: RateLimiter) -> None:
    bucket = Bucket("test", "refill", 2, 1)
    assert [limiter.take(bucket).allowed for _ in range(3)] == [True, True, False]
    time.sleep(0.6)
    assert [limiter.take(bucket).allowed for _ in range(2)] == [True, False]


def test_denied_request_takes_nothing_from_the_other_buckets(limiter: RateLimiter) -> None:
    roomy, tight = Bucket("test", "roomy", 10, 3600), Bucket("test", "tight", 1, 3600)
    assert limiter.take(roomy, tight).allowed
    denied = limiter.take(roomy, tight)
    assert (denied.allowed, denied.limit, denied.remaining) == (False, 1, 0)
    assert 3590 < denied.retry_after_s <= 3600
    assert limiter.take(roomy, cost=0).remaining == 9


def test_buckets_expire(limiter: RateLimiter, redis_client: redis.Redis) -> None:
    limiter.take(Bucket("test", "expiry", 5, 60))
    assert 0 < redis_client.pttl("rl:test:expiry") <= 60_000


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
