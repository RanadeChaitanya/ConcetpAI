from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import RequestResponseEndpoint

from app.deps import client_ip
from app.errors import error_response, internal_error, unavailable
from app.rate_limit import Decision, RateLimiter

log = structlog.get_logger()


def install(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_envelope(request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Adds the request id and rate-limit headers, and applies the per-IP limit on POSTs."""
        limiter: RateLimiter = app.state.limiter
        request_id = str(uuid4())
        is_post = request.method == "POST"
        decision: Decision | None = None
        try:
            bucket = limiter.ip_posts(client_ip(request))
            decision = await run_in_threadpool(limiter.take, bucket, cost=int(is_post))
        except RedisError:
            log.error("rate_limiter_unavailable", request_id=request_id)

        response: Response
        if is_post and decision is None:
            response = unavailable()  # without Redis no limit can be enforced, so refuse writes
        elif decision and not decision.allowed:
            denial = decision.denial()
            response = error_response(denial.status, denial.body)
        else:
            try:
                response = await call_next(request)
            except Exception:
                log.exception("unhandled_error", request_id=request_id, path=request.url.path)
                response = internal_error()

        decision = getattr(request.state, "rate_limit", decision)
        if decision:
            response.headers.update(decision.headers())
        response.headers["X-Request-Id"] = request_id
        return response
