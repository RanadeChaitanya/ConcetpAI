from contracts.models.api import ApiError, ApiErrorBody
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException


class ApiFailure(Exception):
    def __init__(self, status: int, body: ApiErrorBody) -> None:
        self.status = status
        self.body = body


def error_response(status: int, body: ApiErrorBody) -> JSONResponse:
    headers = {"Retry-After": str(body.retry_after_s)} if body.retry_after_s is not None else None
    return JSONResponse(ApiError(error=body).model_dump(), status, headers)


def not_found() -> ApiFailure:
    return ApiFailure(404, ApiErrorBody(code="not_found", message="Not found."))


def unavailable() -> JSONResponse:
    body = ApiErrorBody(code="not_ready", message="Service unavailable.", retry_after_s=5)
    return error_response(503, body)


def internal_error() -> JSONResponse:
    return error_response(500, ApiErrorBody(code="internal", message="Something went wrong."))


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiFailure)
    async def on_failure(_: Request, error: ApiFailure) -> JSONResponse:
        return error_response(error.status, error.body)

    @app.exception_handler(RequestValidationError)
    async def on_invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # Field and reason only: the rejected value may be learner text.
        fields = [
            {"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
            for item in error.errors()
        ]
        body = ApiErrorBody(
            code="invalid_request", message="The request is not valid.", field_errors=fields
        )
        return error_response(422, body)

    @app.exception_handler(HTTPException)
    async def on_http(_: Request, error: HTTPException) -> JSONResponse:
        if error.status_code == 404:
            return error_response(404, not_found().body)
        body = ApiErrorBody(code="invalid_request", message=str(error.detail))
        return error_response(error.status_code, body)

    @app.exception_handler(RedisError)
    async def on_redis(_: Request, __: RedisError) -> JSONResponse:
        return unavailable()
