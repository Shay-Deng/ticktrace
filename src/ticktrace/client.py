"""TickTrace 数据查询服务的 Python 客户端（design §13）。

列表方法返回迭代器，按 next_cursor 自动翻页，调用方不用关心游标::

    from ticktrace.client import TickTraceClient

    with TickTraceClient("http://127.0.0.1:18000") as tt:
        for t in tt.trades("BTC-USDT", "2026-12-08T00:00:00Z", "2026-12-08T01:00:00Z"):
            ...
        bars = list(tt.ashare_daily("sh.601012", "2021-01-01", "2021-12-31", adjust="qfq"))

价格、数量保持服务端返回的字符串；需要计算时用 `decimal_fields()` 转成 Decimal，不经过浮点。
503、504 和连接错误按指数退避重试，其余错误抛 `ApiError`。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping
from datetime import date, datetime
from decimal import Decimal
from types import TracebackType
from typing import Any, Literal, Protocol, Self

import httpx

DEFAULT_URL = "http://127.0.0.1:18000"
RETRY_STATUS = frozenset({503, 504})

Row = dict[str, Any]
TimeArg = str | datetime
DateArg = str | date


class HttpClient(Protocol):
    """发 GET 的 HTTP 客户端：httpx.Client，或测试用的 Starlette TestClient（它基于 httpx2）。"""

    def get(self, url: str, *, params: Any = ...) -> Any: ...

    def close(self) -> None: ...


class ApiError(Exception):
    """服务返回的错误：HTTP 状态码、错误码（design §13.3）和说明。"""

    def __init__(self, status: int, code: str, message: str, details: list[Any] | None = None) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.details = details or []


def _text(v: TimeArg | DateArg) -> str:
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def decimal_fields(row: Row, fields: tuple[str, ...]) -> Row:
    """把指定字段从字符串转成 Decimal（null 保持 None），返回新字典。"""
    out = dict(row)
    for f in fields:
        if out.get(f) is not None:
            out[f] = Decimal(out[f])
    return out


class TickTraceClient:
    def __init__(
        self,
        base_url: str = DEFAULT_URL,
        *,
        timeout: float = 30.0,
        max_retries: int = 3,
        backoff_s: float = 0.5,
        http: HttpClient | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        # 测试时可以传入 FastAPI 的 TestClient（装了 httpx2 时它是 httpx2.Client 的子类）
        self._owns_http = http is None
        if http is None:
            http = httpx.Client(base_url=base_url, timeout=timeout)
        self._http: HttpClient = http
        self.max_retries = max_retries
        self.backoff_s = backoff_s
        self._sleep = sleep
        self.requests = 0
        self.retries = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def get(self, path: str, params: Mapping[str, Any] | None = None) -> Any:
        """发一次 GET，返回解析后的 JSON；可重试的错误按 backoff_s × 2^n 退避。"""
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        attempt = 0
        while True:
            self.requests += 1
            try:
                resp = self._http.get(path, params=clean)
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise ApiError(0, "connection_error", str(exc)) from exc
            else:
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code not in RETRY_STATUS or attempt >= self.max_retries:
                    raise _error(resp)
            self.retries += 1
            self._sleep(self.backoff_s * 2**attempt)
            attempt += 1

    def pages(self, path: str, params: Mapping[str, Any]) -> Iterator[list[Row]]:
        """逐页返回，直到 next_cursor 为 null。"""
        cursor: str | None = None
        while True:
            page = self.get(path, {**params, "cursor": cursor})
            yield page["data"]
            cursor = page["next_cursor"]
            if cursor is None:
                return

    def paginate(self, path: str, params: Mapping[str, Any]) -> Iterator[Row]:
        for page in self.pages(path, params):
            yield from page

    def health(self) -> Any:
        return self.get("/health")

    def catalog(self) -> Any:
        return self.get("/v1/catalog")

    def universe(self, as_of: DateArg, *, known_at: TimeArg | None = None) -> Any:
        """as_of 当天在市的股票（时点正确，design §6.7、§14.1）。"""
        known = None if known_at is None else _text(known_at)
        return self.get("/v1/universe", {"date": _text(as_of), "known_at": known})

    def index_members(self, index: str, as_of: DateArg) -> Any:
        """as_of 当天有效的指数名单：index 为 hs300、zz500 或 sz50（design §6.7、§14.1）。"""
        return self.get("/v1/index-members", {"index": index, "date": _text(as_of)})

    def candles(
        self, inst_id: str, start: TimeArg, end: TimeArg, *, exchange: str = "okx", page_size: int = 1440
    ) -> Iterator[Row]:
        params = {"inst_id": inst_id, "start": _text(start), "end": _text(end), "exchange": exchange}
        return self.paginate("/v1/candles", {**params, "limit": page_size})

    def trades(
        self,
        inst_id: str,
        start: TimeArg,
        end: TimeArg,
        *,
        exchange: str = "okx",
        page_size: int = 1000,
        lineage: bool = False,
    ) -> Iterator[Row]:
        params = {"inst_id": inst_id, "start": _text(start), "end": _text(end), "exchange": exchange}
        return self.paginate("/v1/trades", {**params, "limit": page_size, "lineage": lineage})

    def ashare_daily(
        self,
        code: str,
        start: DateArg,
        end: DateArg,
        *,
        adjust: Literal["none", "qfq", "hfq"] = "none",
        page_size: int = 1000,
    ) -> Iterator[Row]:
        params = {"code": code, "start": _text(start), "end": _text(end), "adjust": adjust}
        return self.paginate("/v1/ashare/daily", {**params, "limit": page_size})

    def quality_results(
        self,
        *,
        target: str | None = None,
        rule: str | None = None,
        passed: bool | None = None,
        start: TimeArg | None = None,
        end: TimeArg | None = None,
        page_size: int = 200,
    ) -> Iterator[Row]:
        params = {
            "target": target,
            "rule": rule,
            "passed": passed,
            "start": None if start is None else _text(start),
            "end": None if end is None else _text(end),
            "limit": page_size,
        }
        return self.paginate("/v1/quality/results", params)

    def reconcile_daily(
        self,
        start: DateArg,
        end: DateArg,
        *,
        inst_id: str | None = None,
        exchange: str = "okx",
        passed: bool | None = None,
        page_size: int = 200,
    ) -> Iterator[Row]:
        params = {
            "start": _text(start),
            "end": _text(end),
            "inst_id": inst_id,
            "exchange": exchange,
            "passed": passed,
            "limit": page_size,
        }
        return self.paginate("/v1/reconcile/daily", params)


def _error(resp: Any) -> ApiError:
    try:
        err = resp.json()["error"]
        return ApiError(resp.status_code, err["code"], err["message"], err.get("details"))
    except (ValueError, KeyError, TypeError):
        return ApiError(resp.status_code, "http_error", resp.text[:200])
