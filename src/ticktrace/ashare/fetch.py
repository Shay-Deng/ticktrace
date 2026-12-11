"""baostock 拉取：重试、计数、整页读取（design §2.3、§6.5）。

baostock 是同步的套接字客户端，所有接口返回 ResultData：`error_code == "0"` 表示成功，
`next()` 会在需要时自动请求下一页。这里把一次查询包装成 `Response`（请求参数、字段、全部行、收到时间），
失败时按指数退避重试，并在 `FetchStats` 中计数。
"""

# baostock 导入时会加载 pandas，只在真正拉取时才导入
# ruff: noqa: PLC0415

from __future__ import annotations

import contextlib
import io
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger(__name__)

# 不复权与厂商复权日线共用的字段（design §2.3）
K_FIELDS = "date,code,open,high,low,close,preclose,volume,amount,adjustflag,tradestatus,isST"
# baostock 复权标志：3 不复权、2 前复权、1 后复权
FLAG_RAW, FLAG_QFQ, FLAG_HFQ = "3", "2", "1"
# 复权因子从最早的日期取全量：前复权因子会随每次新的除权日整体变化（design §7.2）
FACTOR_START = "1990-01-01"


class FetchError(RuntimeError):
    """重试用尽仍失败。"""


class ResultLike(Protocol):
    error_code: str
    error_msg: str
    fields: list[str]

    def next(self) -> bool: ...

    def get_row_data(self) -> list[str]: ...


class BaostockApi(Protocol):
    """baostock 模块中用到的函数（测试时用假实现替换）。"""

    def login(self) -> Any: ...

    def logout(self) -> Any: ...

    def query_history_k_data_plus(
        self, code: str, fields: str, start_date: str, end_date: str, frequency: str, adjustflag: str
    ) -> ResultLike: ...

    def query_adjust_factor(self, code: str, start_date: str, end_date: str) -> ResultLike: ...

    def query_stock_basic(self) -> ResultLike: ...

    def query_trade_dates(self, start_date: str, end_date: str) -> ResultLike: ...

    def query_hs300_stocks(self, date: str) -> ResultLike: ...

    def query_zz500_stocks(self, date: str) -> ResultLike: ...

    def query_sz50_stocks(self, date: str) -> ResultLike: ...


# 指数代号 → (baostock 接口名, 成分股数)，design §6.7
INDEXES: dict[str, tuple[str, int]] = {
    "hs300": ("query_hs300_stocks", 300),
    "zz500": ("query_zz500_stocks", 500),
    "sz50": ("query_sz50_stocks", 50),
}


@dataclass(frozen=True, slots=True)
class Response:
    """一次查询的完整结果。query 原样写入原始层的 `q` 字段。"""

    query: dict[str, str]
    fields: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    recv_ns: int


@dataclass(slots=True)
class FetchStats:
    requests: int = 0
    retries: int = 0
    failures: int = 0
    errors: list[str] = field(default_factory=list)


def _default_api() -> BaostockApi:
    import baostock

    api: BaostockApi = baostock
    return api


class BaostockFetcher:
    """带重试的 baostock 查询。用作上下文管理器：进入时登录，退出时登出。"""

    def __init__(
        self,
        api: BaostockApi | None = None,
        *,
        max_attempts: int = 3,
        backoff_s: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        clock_ns: Callable[[], int] = time.time_ns,
    ) -> None:
        self.api = api if api is not None else _default_api()
        self.max_attempts = max_attempts
        self.backoff_s = backoff_s
        self.sleep = sleep
        self.clock_ns = clock_ns
        self.stats = FetchStats()

    def __enter__(self) -> BaostockFetcher:
        self._login()
        return self

    def __exit__(self, *exc: object) -> None:
        # baostock 登录、登出会向标准输出打印提示，收进日志，避免污染命令行的 JSON 输出
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.api.logout()
        log.debug("baostock: %s", out.getvalue().strip())

    def _login(self) -> None:
        for attempt in range(self.max_attempts):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                lg = self.api.login()
            log.debug("baostock: %s", out.getvalue().strip())
            if str(getattr(lg, "error_code", "")) == "0":
                return
            self.stats.retries += 1
            self.sleep(self.backoff_s * 2**attempt)
        self.stats.failures += 1
        raise FetchError("baostock 登录失败")

    def k_daily(self, code: str, start: str, end: str, flag: str) -> Response:
        query = {
            "api": "query_history_k_data_plus",
            "code": code,
            "fields": K_FIELDS,
            "start_date": start,
            "end_date": end,
            "frequency": "d",
            "adjustflag": flag,
        }
        return self._call(
            query, lambda: self.api.query_history_k_data_plus(code, K_FIELDS, start, end, "d", flag)
        )

    def adj_factor(self, code: str, end: str) -> Response:
        query = {
            "api": "query_adjust_factor",
            "code": code,
            "start_date": FACTOR_START,
            "end_date": end,
        }
        return self._call(query, lambda: self.api.query_adjust_factor(code, FACTOR_START, end))

    def stock_basic(self) -> Response:
        """全部证券（含已退市）的基本资料，design §6.7。"""
        return self._call({"api": "query_stock_basic"}, self.api.query_stock_basic)

    def trade_dates(self, start: str, end: str) -> Response:
        query = {"api": "query_trade_dates", "start_date": start, "end_date": end}
        return self._call(query, lambda: self.api.query_trade_dates(start, end))

    def index_members(self, index: str, day: str) -> Response:
        """某日期时点的指数成分。index 为 INDEXES 的键。"""
        api_name, _ = INDEXES[index]
        fn: Callable[[str], ResultLike] = getattr(self.api, api_name)
        query = {"api": api_name, "index": index, "date": day}
        return self._call(query, lambda: fn(day))

    def _call(self, query: dict[str, str], fn: Callable[[], ResultLike]) -> Response:
        last_error = ""
        for attempt in range(self.max_attempts):
            self.stats.requests += 1
            try:
                rs = fn()
                rows: list[tuple[str, ...]] = []
                while rs.error_code == "0" and rs.next():
                    rows.append(tuple(rs.get_row_data()))
                # 翻页失败时 next() 返回 False 且 error_code 变为非 0，不能当作结束
                if rs.error_code == "0":
                    return Response(query, tuple(rs.fields), tuple(rows), self.clock_ns())
                last_error = f"{rs.error_code} {rs.error_msg}"
            except (OSError, ValueError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            log.warning("baostock 查询失败（第 %d 次）%s: %s", attempt + 1, query, last_error)
            self.stats.errors.append(last_error)
            if attempt + 1 < self.max_attempts:
                self.stats.retries += 1
                self.sleep(self.backoff_s * 2**attempt)
                # 连接断开后 baostock 需要重新登录
                with contextlib.redirect_stdout(io.StringIO()):
                    self.api.login()
        self.stats.failures += 1
        raise FetchError(f"重试 {self.max_attempts} 次仍失败: {query}: {last_error}")
