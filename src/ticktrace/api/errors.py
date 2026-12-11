"""统一的错误响应（design §13.3）：`{"error": {"code", "message", "details"}}`。"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger(__name__)

# ClickHouse 服务端错误码
CH_TIMEOUT_EXCEEDED = 159
CH_READONLY = 164


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: list[Any] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or []


def error_body(code: str, message: str, details: list[Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or []}}


def _respond(status: int, code: str, message: str, details: list[Any] | None = None) -> JSONResponse:
    return JSONResponse(error_body(code, message, details), status_code=status)


async def _api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return _respond(exc.status, exc.code, exc.message, exc.details)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    details = [
        {"loc": ".".join(str(p) for p in e.get("loc", ())), "msg": e.get("msg", "")} for e in exc.errors()
    ]
    return _respond(400, "invalid_param", "请求参数不合法", details)


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    return _respond(exc.status_code, code, str(exc.detail))


async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
    # 详情只进日志，响应里不带 SQL 和堆栈
    log.exception("未处理的异常", exc_info=exc)
    return _respond(500, "internal", "服务内部错误")


def install(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected)


def from_clickhouse(exc: Exception) -> ApiError:
    """把 clickhouse-connect 的异常映射成对外错误码。"""
    code = getattr(exc, "code", None)
    if code == CH_TIMEOUT_EXCEEDED:
        return ApiError(504, "db_timeout", "查询超时，请缩小时间范围或每页行数")
    if code is None:
        return ApiError(503, "db_unavailable", "ClickHouse 不可用")
    log.error("ClickHouse 错误 %s：%s", code, exc)
    return ApiError(500, "internal", "服务内部错误")
