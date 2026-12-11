"""baostock 拉取的重试与计数（design §6.5）。用假接口代替网络。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from ticktrace.ashare.fetch import FLAG_RAW, BaostockFetcher, FetchError


@dataclass
class FakeResult:
    rows: list[list[str]]
    fields: list[str]
    error_code: str = "0"
    error_msg: str = "success"
    # 读到第几行之后翻页失败（模拟分页请求出错）
    fail_after: int | None = None
    _i: int = 0

    def next(self) -> bool:
        if self.fail_after is not None and self._i >= self.fail_after:
            self.error_code, self.error_msg = "10002007", "网络接收错误"
            return False
        return self._i < len(self.rows)

    def get_row_data(self) -> list[str]:
        self._i += 1
        return self.rows[self._i - 1]


@dataclass
class FakeLogin:
    error_code: str


@dataclass
class FakeApi:
    """按顺序返回预设结果；元素是异常时抛出。"""

    results: list[Any]
    login_codes: list[str] = field(default_factory=lambda: ["0"] * 20)
    calls: list[tuple[str, tuple[Any, ...]]] = field(default_factory=list)

    def login(self) -> FakeLogin:
        self.calls.append(("login", ()))
        return FakeLogin(self.login_codes.pop(0))

    def logout(self) -> None:
        self.calls.append(("logout", ()))

    def _next(self) -> FakeResult:
        item = self.results.pop(0)
        if isinstance(item, Exception):
            raise item
        assert isinstance(item, FakeResult)
        return item

    def query_history_k_data_plus(self, *args: Any) -> FakeResult:
        self.calls.append(("k", args))
        return self._next()

    def query_adjust_factor(self, *args: Any) -> FakeResult:
        self.calls.append(("factor", args))
        return self._next()

    def query_stock_basic(self) -> FakeResult:
        self.calls.append(("stock_basic", ()))
        return self._next()

    def query_trade_dates(self, *args: Any) -> FakeResult:
        self.calls.append(("trade_dates", args))
        return self._next()

    def query_hs300_stocks(self, *args: Any) -> FakeResult:
        self.calls.append(("hs300", args))
        return self._next()

    def query_zz500_stocks(self, *args: Any) -> FakeResult:
        self.calls.append(("zz500", args))
        return self._next()

    def query_sz50_stocks(self, *args: Any) -> FakeResult:
        self.calls.append(("sz50", args))
        return self._next()


ROWS = [["2024-06-03", "sh.600000", "8.28"], ["2024-06-04", "sh.600000", "8.30"]]
FIELDS = ["date", "code", "close"]


def _fetcher(api: FakeApi) -> BaostockFetcher:
    return BaostockFetcher(api, max_attempts=3, backoff_s=0.0, sleep=lambda _: None, clock_ns=lambda: 42)


def test_success_reads_all_rows() -> None:
    api = FakeApi([FakeResult(ROWS, FIELDS)])
    with _fetcher(api) as f:
        resp = f.k_daily("sh.600000", "2024-06-01", "2024-06-05", FLAG_RAW)
    assert resp.rows == tuple(tuple(r) for r in ROWS)
    assert resp.fields == tuple(FIELDS)
    assert resp.recv_ns == 42
    assert resp.query["adjustflag"] == "3"
    assert (f.stats.requests, f.stats.retries, f.stats.failures) == (1, 0, 0)
    assert api.calls[0][0] == "login"
    assert api.calls[-1][0] == "logout"


def test_retry_counts_error_code_exception_and_page_failure() -> None:
    api = FakeApi(
        [
            FakeResult([], FIELDS, error_code="10002007"),
            OSError("连接被重置"),
            FakeResult(ROWS, FIELDS, fail_after=1),
            FakeResult(ROWS, FIELDS),
        ]
    )
    f = _fetcher(api)
    with pytest.raises(FetchError):
        f.adj_factor("sh.600000", "2024-12-31")
    assert (f.stats.requests, f.stats.retries, f.stats.failures) == (3, 2, 1)
    assert len(f.stats.errors) == 3
    # 第 4 个结果仍然可用：下一次查询成功
    resp = f.adj_factor("sh.600000", "2024-12-31")
    assert len(resp.rows) == 2
    assert f.stats.requests == 4
    assert resp.query["start_date"] == "1990-01-01"


def test_login_failure_counted() -> None:
    api = FakeApi([], login_codes=["1", "1", "1"])
    f = _fetcher(api)
    with pytest.raises(FetchError):
        f.__enter__()
    assert (f.stats.retries, f.stats.failures) == (3, 1)
