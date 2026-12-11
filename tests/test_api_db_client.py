"""只读数据库层与 Python 客户端的单元测试（design §13.3～§13.4）。"""

from __future__ import annotations

import threading
from typing import Any

import httpx
import pytest
from clickhouse_connect.driver.exceptions import DatabaseError, OperationalError
from fastapi.testclient import TestClient

from ticktrace import cli
from ticktrace.api import commands
from ticktrace.api.app import create_app
from ticktrace.api.db import ClickHouseDB
from ticktrace.api.errors import ApiError, from_clickhouse
from ticktrace.api.settings import ApiConfig
from ticktrace.client import ApiError as ClientError
from ticktrace.client import TickTraceClient, decimal_fields

from .test_api import FakeDB, trade_row


class StubClient:
    def __init__(self, exc: Exception | None = None) -> None:
        self.exc = exc
        self.calls: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    def query(self, sql: str, parameters: dict[str, Any], settings: dict[str, Any]) -> Any:
        self.calls.append((sql, parameters, settings))
        if self.exc:
            raise self.exc

        class R:
            result_rows = ((1,),)
            column_names = ("x",)

        return R()


def db_with(stub: StubClient, **kw: Any) -> ClickHouseDB:
    db = ClickHouseDB(ApiConfig(**kw))
    db._client = stub
    return db


def test_readonly_settings_and_query() -> None:
    db = ClickHouseDB(ApiConfig(query_timeout=7, max_memory=123))
    assert db.base_settings == {"readonly": 2, "max_execution_time": 7, "max_memory_usage": 123}
    stub = StubClient()
    db._client = stub
    assert db.query("SELECT 1", {"a": 1}, {"join_use_nulls": 1}) == [(1,)]
    assert stub.calls == [("SELECT 1", {"a": 1}, {"join_use_nulls": 1})]


def test_overloaded_when_no_slot() -> None:
    db = db_with(StubClient(), max_inflight=1, queue_timeout=0.01)
    assert db._slots.acquire()
    with pytest.raises(ApiError) as e:
        db.query("SELECT 1", {})
    assert (e.value.status, e.value.code) == (503, "overloaded")
    db._slots.release()
    # 出错后名额要归还
    bad = db_with(StubClient(OperationalError("down")), max_inflight=1)
    for _ in range(3):
        with pytest.raises(ApiError):
            bad.query("SELECT 1", {})


def test_clickhouse_error_mapping() -> None:
    cases = [
        (OperationalError("conn refused"), 503, "db_unavailable"),
        (DatabaseError("timeout", code=159), 504, "db_timeout"),
        (DatabaseError("readonly", code=164), 500, "internal"),
    ]
    for exc, status, code in cases:
        err = from_clickhouse(exc)
        assert (err.status, err.code) == (status, code)
        with pytest.raises(ApiError) as e:
            db_with(StubClient(exc)).query("SELECT 1", {})
        assert e.value.code == code


def test_unreachable_clickhouse_gives_503() -> None:
    # 没有服务在监听的端口：第一次查询时建连接失败，按 503 返回
    from ticktrace.config import ClickHouseConfig

    db = ClickHouseDB(ApiConfig(), ClickHouseConfig(host="127.0.0.1", port=1))
    r = TestClient(create_app(db, ApiConfig(cache_ttl=0))).get("/health")
    assert r.status_code == 503


def paged_db() -> FakeDB:
    rows = [trade_row(i) for i in range(7)]

    def route(sql: str, params: Any) -> list[Any]:
        after = int(params.get("c0", "0"))
        return [r for r in rows if r[0] > after][: params["limit"]]

    return FakeDB({"FROM trades FINAL": route})


def test_client_paginates_all_pages() -> None:
    app = create_app(paged_db(), ApiConfig(cache_ttl=0))
    tt = TickTraceClient(http=TestClient(app))
    got = list(tt.trades("BTC-USDT", "2026-12-08T00:00:00Z", "2026-12-08T01:00:00Z", page_size=3))
    assert [t["trade_id"] for t in got] == list(range(1000, 1007))
    # 7 行、每页 3 行：3 次请求
    assert (tt.requests, tt.retries) == (3, 0)
    assert decimal_fields(got[0], ("price", "missing"))["price"].as_tuple().exponent == -8


def test_client_retries_then_raises() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] <= 2:
            return httpx.Response(503, json={"error": {"code": "overloaded", "message": "满", "details": []}})
        return httpx.Response(200, json={"data": [{"a": 1}], "count": 1, "next_cursor": None})

    sleeps: list[float] = []
    http = httpx.Client(base_url="http://t", transport=httpx.MockTransport(handler))
    tt = TickTraceClient(http=http, sleep=sleeps.append, backoff_s=0.1)
    assert list(tt.paginate("/v1/x", {})) == [{"a": 1}]
    assert sleeps == [0.1, 0.2]

    def bad(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"code": "invalid_param", "message": "m", "details": [1]}})

    tt = TickTraceClient(http=httpx.Client(base_url="http://t", transport=httpx.MockTransport(bad)))
    with pytest.raises(ClientError) as e:
        tt.health()
    assert (e.value.status, e.value.code, e.value.details) == (400, "invalid_param", [1])

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    tt = TickTraceClient(
        http=httpx.Client(base_url="http://t", transport=httpx.MockTransport(broken)),
        max_retries=1,
        sleep=lambda _: None,
    )
    with pytest.raises(ClientError) as e:
        tt.catalog()
    assert e.value.code == "connection_error"

    def html(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="<html>bad gateway</html>")

    tt = TickTraceClient(http=httpx.Client(base_url="http://t", transport=httpx.MockTransport(html)))
    with pytest.raises(ClientError) as e:
        tt.health()
    assert e.value.code == "http_error"


def test_client_builds_params() -> None:
    seen: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json={"data": [], "count": 0, "next_cursor": None})

    with TickTraceClient("http://t") as tt:
        tt._http = httpx.Client(base_url="http://t", transport=httpx.MockTransport(handler))
        list(tt.candles("BTC-USDT", "2026-12-08", "2026-12-09"))
        list(tt.ashare_daily("sh.600519", "2021-01-01", "2021-12-31", adjust="hfq"))
        list(tt.quality_results(target="trades", passed=False))
        list(tt.reconcile_daily("2026-12-01", "2026-12-10", inst_id="BTC-USDT"))
    assert seen[1].params["adjust"] == "hfq"
    assert seen[2].params["passed"] == "false"
    assert "start" not in seen[2].params
    assert seen[3].params["inst_id"] == "BTC-USDT"


def test_concurrent_requests_share_db() -> None:
    db = paged_db()
    c = TestClient(create_app(db, ApiConfig(cache_ttl=0, max_inflight=2)))
    q = {"inst_id": "BTC-USDT", "start": "2026-12-08T00:00:00Z", "end": "2026-12-08T01:00:00Z"}
    codes: list[int] = []
    lock = threading.Lock()

    def one() -> None:
        code = c.get("/v1/trades", params=q).status_code
        with lock:
            codes.append(code)

    threads = [threading.Thread(target=one) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codes == [200] * 8
    assert len(db.calls) == 8


def test_api_serve_command(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}
    import uvicorn

    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: seen.update(app=app, **kw))
    args = cli.build_parser().parse_args(
        ["api", "serve", "--port", "18001", "--workers", "2", "--no-access-log"]
    )
    assert args.handler is commands._serve
    assert args.handler(args) == 0
    assert seen["app"] == "ticktrace.api.app:create_app"
    assert (seen["factory"], seen["port"], seen["workers"], seen["access_log"]) == (True, 18001, 2, False)
