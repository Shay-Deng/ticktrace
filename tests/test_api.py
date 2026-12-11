"""查询服务单元测试：假数据库，检查参数校验、分页、缓存、错误码（design §13）。"""

from __future__ import annotations

import base64
import json
import threading
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ticktrace.api.app import create_app
from ticktrace.api.cache import TTLCache
from ticktrace.api.cursor import decode_cursor, encode_cursor
from ticktrace.api.errors import ApiError
from ticktrace.api.settings import ApiConfig


class FakeDB:
    """按 SQL 子串返回固定行；记录每次查询。"""

    def __init__(self, routes: dict[str, Any] | None = None) -> None:
        self.routes = routes or {}
        self.calls: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    def query(
        self, sql: str, params: Mapping[str, Any], settings: Mapping[str, Any] | None = None
    ) -> list[Sequence[Any]]:
        self.calls.append((sql, dict(params), dict(settings or {})))
        for key, rows in self.routes.items():
            if key in sql:
                if isinstance(rows, Exception):
                    raise rows
                if callable(rows):
                    return list(rows(sql, params))
                return list(rows)
        return []


def make(db: FakeDB, ttl: float = 0.0) -> TestClient:
    cfg = ApiConfig(cache_ttl=ttl, cache_entries=16, cache_max_bytes=1 << 20)
    return TestClient(create_app(db, cfg), raise_server_exceptions=False)


def trade_row(i: int) -> tuple[Any, ...]:
    return (
        1000 + i,
        datetime(2026, 12, 8, 0, 0, i % 60, 5000, tzinfo=UTC),
        Decimal("98000.10000000"),
        Decimal("0E-8"),
        "buy",
        datetime(2026, 12, 8, 0, 0, i % 60, 123456, tzinfo=UTC),
        "ws",
    )


TRADES_Q = {"inst_id": "BTC-USDT", "start": "2026-12-08T00:00:00Z", "end": "2026-12-08T01:00:00Z"}


def test_trades_page_and_cursor() -> None:
    db = FakeDB({"FROM trades FINAL": [trade_row(i) for i in range(4)]})
    c = make(db)
    r = c.get("/v1/trades", params={**TRADES_Q, "limit": 3})
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 3
    assert [t["trade_id"] for t in body["data"]] == [1000, 1001, 1002]
    first = body["data"][0]
    # Decimal 原样成字符串，0E-8 写成定点；时间按列精度写成 UTC
    assert (first["price"], first["size"]) == ("98000.10000000", "0.00000000")
    assert (first["exch_ts"], first["recv_ts"]) == ("2026-12-08T00:00:00.005Z", "2026-12-08T00:00:00.123456Z")
    sql, params, _ = db.calls[0]
    # 请求内容只出现在参数里，SQL 文本里没有
    assert "BTC-USDT" not in sql
    assert params["inst"] == "BTC-USDT"
    assert params["limit"] == 4
    assert params["start"] == "2026-12-08 00:00:00.000000"
    assert decode_cursor(body["next_cursor"], "trades", 1) == ["1002"]

    c.get("/v1/trades", params={**TRADES_Q, "limit": 3, "cursor": body["next_cursor"]})
    sql2, params2, _ = db.calls[1]
    assert "(trade_id) > ({c0:UInt64})" in sql2
    assert params2["c0"] == "1002"


def test_last_page_has_no_cursor_and_lineage_columns() -> None:
    rows = [(*trade_row(0), "b1", "raw/x.jsonl.gz", 7, 42)]
    db = FakeDB({"FROM trades FINAL": rows})
    body = make(db).get("/v1/trades", params={**TRADES_Q, "lineage": "true"}).json()
    assert body["next_cursor"] is None
    assert body["data"][0]["raw_offset"] == 7
    assert "raw_file" in db.calls[0][0]


def test_timezone_conversion() -> None:
    db = FakeDB()
    q = {"inst_id": "BTC-USDT", "start": "2026-12-08T08:00:00+08:00", "end": "2026-12-08T09:00:00"}
    assert make(db).get("/v1/candles", params=q).status_code == 200
    assert (db.calls[0][1]["start"], db.calls[0][1]["end"]) == (
        "2026-12-08 00:00:00.000000",
        "2026-12-08 09:00:00.000000",
    )


@pytest.mark.parametrize(
    ("path", "params", "status", "code"),
    [
        ("/v1/trades", {**TRADES_Q, "inst_id": "btc-usdt"}, 400, "invalid_param"),
        ("/v1/trades", {**TRADES_Q, "inst_id": "BTC-USDT' OR 1=1"}, 400, "invalid_param"),
        ("/v1/trades", {**TRADES_Q, "limit": 5001}, 400, "invalid_param"),
        ("/v1/trades", {**TRADES_Q, "limit": 0}, 400, "invalid_param"),
        ("/v1/trades", {"inst_id": "BTC-USDT"}, 400, "invalid_param"),
        ("/v1/trades", {**TRADES_Q, "end": TRADES_Q["start"]}, 400, "invalid_param"),
        ("/v1/trades", {**TRADES_Q, "end": "2026-12-16T00:00:00Z"}, 400, "range_too_large"),
        ("/v1/trades", {**TRADES_Q, "cursor": "not_a_cursor"}, 400, "invalid_cursor"),
        ("/v1/candles", {**TRADES_Q, "end": "2027-01-09T00:00:00Z"}, 400, "range_too_large"),
        (
            "/v1/ashare/daily",
            {"code": "600519", "start": "2021-01-01", "end": "2021-02-01"},
            400,
            "invalid_param",
        ),
        (
            "/v1/ashare/daily",
            {"code": "sh.600519", "start": "2021-01-01", "end": "2021-02-01", "adjust": "x"},
            400,
            "invalid_param",
        ),
        (
            "/v1/ashare/daily",
            {"code": "sh.600519", "start": "2021-02-01", "end": "2021-01-01"},
            400,
            "invalid_param",
        ),
        ("/v1/reconcile/daily", {"start": "2020-01-01", "end": "2026-01-01"}, 400, "range_too_large"),
        ("/v1/quality/results", {"target": "Bad Table"}, 400, "invalid_param"),
        ("/v1/nope", {}, 404, "not_found"),
    ],
)
def test_validation_errors(path: str, params: dict[str, Any], status: int, code: str) -> None:
    db = FakeDB()
    r = make(db).get(path, params=params)
    assert r.status_code == status
    assert r.json()["error"]["code"] == code
    # 校验失败的请求不访问数据库
    assert db.calls == []


def test_cursor_from_other_endpoint_rejected() -> None:
    cur = encode_cursor("candles", ["2026-12-08 00:00:00.000000"])
    r = make(FakeDB()).get("/v1/trades", params={**TRADES_Q, "cursor": cur})
    assert r.json()["error"]["code"] == "invalid_cursor"


def test_cursor_codec() -> None:
    cur = encode_cursor("reconcile_daily", ["2026-12-08", "okx", "BTC-USDT"])
    assert decode_cursor(cur, "reconcile_daily", 3) == ["2026-12-08", "okx", "BTC-USDT"]
    for bad in ("@@@", base64.urlsafe_b64encode(b"[1]").decode(), cur):
        with pytest.raises(ApiError):
            decode_cursor(bad, "reconcile_daily", 2)
    wrong_type = base64.urlsafe_b64encode(json.dumps({"e": "x", "k": [1]}).encode()).decode()
    with pytest.raises(ApiError):
        decode_cursor(wrong_type, "x", 1)


def test_db_errors_map_to_status() -> None:
    for exc, status, code in [
        (ApiError(503, "overloaded", "满"), 503, "overloaded"),
        (ApiError(504, "db_timeout", "超时"), 504, "db_timeout"),
        (RuntimeError("boom SELECT secret"), 500, "internal"),
    ]:
        r = make(FakeDB({"FROM candles_1m": exc})).get("/v1/candles", params=TRADES_Q)
        assert r.status_code == status
        assert r.json()["error"]["code"] == code
        assert "SELECT" not in r.text


def test_cache_hit_miss_and_param_order() -> None:
    db = FakeDB({"FROM trades FINAL": [trade_row(0)]})
    c = make(db, ttl=60)
    r1 = c.get("/v1/trades", params=TRADES_Q)
    r2 = c.get("/v1/trades", params=dict(reversed(list(TRADES_Q.items()))))
    assert (r1.headers["x-cache"], r2.headers["x-cache"]) == ("MISS", "HIT")
    assert r1.content == r2.content
    assert len(db.calls) == 1
    # 错误响应不缓存
    c.get("/v1/trades", params={**TRADES_Q, "cursor": "bad"})
    c.get("/v1/trades", params={**TRADES_Q, "cursor": "bad"})
    assert len(db.calls) == 1


def test_ttl_cache_expiry_lru_and_size() -> None:
    now = [0.0]
    cache = TTLCache(ttl=5, max_entries=2, max_bytes=10, clock=lambda: now[0])
    assert cache.put("a", b"1")
    assert cache.get("a") == b"1"
    now[0] = 5.0
    # 到期即失效
    assert cache.get("a") is None
    cache.put("a", b"1")
    cache.put("b", b"2")
    cache.get("a")
    cache.put("c", b"3")
    # b 最久未用，被淘汰
    assert (cache.get("b"), cache.get("a"), cache.get("c")) == (None, b"1", b"3")
    assert not cache.put("big", b"x" * 11)
    assert (cache.stats.evictions, cache.stats.skipped_large, len(cache)) == (1, 1, 2)
    off = TTLCache(ttl=0, max_entries=2, max_bytes=10)
    assert not off.put("a", b"1")
    assert off.get("a") is None


def test_ashare_adjusted_join_and_nulls() -> None:
    row = (date(2021, 6, 23), None, None, None, None, None, Decimal("79.78"), 100, Decimal("1.5"), 1, 0)
    db = FakeDB({"LEFT JOIN": [row]})
    q = {"code": "sh.601012", "start": "2021-06-01", "end": "2021-06-30", "adjust": "qfq"}
    body = make(db).get("/v1/ashare/daily", params=q).json()
    assert body["data"][0]["close"] is None
    assert body["data"][0]["raw_close"] == "79.78"
    sql, params, settings = db.calls[0]
    assert "a.qfq_close AS close" in sql
    assert "a.fore_factor AS factor" in sql
    assert settings == {"join_use_nulls": 1}
    assert params["code"] == "sh.601012"
    make(db).get("/v1/ashare/daily", params={**q, "adjust": "hfq"})
    assert "a.back_factor AS factor" in db.calls[1][0]


def test_ashare_raw() -> None:
    row = (date(2021, 6, 23), *[Decimal("1.00000000")] * 5, 100, Decimal("1.5"), 1, 0)
    db = FakeDB({"FROM ashare_daily FINAL": [row, row]})
    q: dict[str, Any] = {"code": "sh.601012", "start": "2021-06-01", "end": "2021-06-30", "limit": 1}
    body = make(db).get("/v1/ashare/daily", params=q).json()
    assert body["data"][0]["preclose"] == "1.00000000"
    assert decode_cursor(body["next_cursor"], "ashare_daily", 1) == ["2021-06-23"]


def test_quality_results_filters_and_desc_cursor() -> None:
    ts = datetime(2026, 12, 10, 20, 0, 0, 123000, tzinfo=UTC)
    row = (ts, "run1", "r1", "null_value", "error", "trades", "scope", 10, 0, 1, 1.5, "{}")
    db = FakeDB({"FROM dq_results": [row, row]})
    q: dict[str, Any] = {
        "target": "trades",
        "rule": "r1",
        "passed": "true",
        "start": "2026-12-01",
        "end": "2026-12-11",
        "limit": 1,
    }
    c = make(db)
    body = c.get("/v1/quality/results", params=q).json()
    assert body["data"][0]["passed"] is True
    assert body["data"][0]["started_at"] == "2026-12-10T20:00:00.123Z"
    sql, params, _ = db.calls[0]
    assert "ORDER BY started_at DESC, run_id DESC, rule DESC" in sql
    assert (params["target"], params["rule"], params["passed"]) == ("trades", "r1", 1)
    c.get("/v1/quality/results", params={**q, "cursor": body["next_cursor"]})
    assert (
        "(started_at, run_id, rule) < ({c0:DateTime64(6, 'UTC')}, {c1:String}, {c2:String})" in db.calls[1][0]
    )
    assert db.calls[1][1]["c0"] == "2026-12-10 20:00:00.123000"
    # 不给时间时默认最近 7 天
    c.get("/v1/quality/results")
    assert "start" in db.calls[2][1]


def test_reconcile_filters() -> None:
    db = FakeDB()
    q = {"start": "2026-12-01", "end": "2026-12-10", "inst_id": "BTC-USDT", "passed": "false"}
    body = make(db).get("/v1/reconcile/daily", params=q).json()
    assert body == {"data": [], "count": 0, "next_cursor": None}
    assert (db.calls[0][1]["inst"], db.calls[0][1]["passed"]) == ("BTC-USDT", 0)


def test_catalog_merges_trades_and_candles() -> None:
    t0, t1 = datetime(2026, 12, 1, 16, tzinfo=UTC), datetime(2026, 12, 10, 15, 59, tzinfo=UTC)
    db = FakeDB(
        {
            "FROM trades": [("okx", "BTC-USDT", t0, t1), ("okx", "ETH-USDT", t0, t1)],
            "FROM candles_1m": [("okx", "BTC-USDT", t0, t1, 100), ("okx", "SOL-USDT", t0, t1, 5)],
            "FROM ashare_daily": [("sh.600519", date(2020, 1, 2), date(2026, 12, 10), 1682)],
        }
    )
    body = make(db).get("/v1/catalog").json()
    assert [x["inst_id"] for x in body["crypto"]] == ["BTC-USDT", "ETH-USDT", "SOL-USDT"]
    assert body["crypto"][0]["candles"] == 100
    assert body["crypto"][0]["trades_first"] == "2026-12-01T16:00:00.000Z"
    assert body["ashare"] == [
        {"code": "sh.600519", "first": "2020-01-02", "last": "2026-12-10", "rows": 1682}
    ]


def test_health_ok_and_degraded() -> None:
    ok = make(FakeDB({"version()": [("25.8",)]})).get("/health")
    assert ok.status_code == 200
    assert ok.json()["clickhouse"]["version"] == "25.8"
    bad = make(FakeDB({"version()": ApiError(503, "db_unavailable", "x")})).get("/health")
    assert bad.status_code == 503
    assert bad.json()["clickhouse"] == {"ok": False, "error": "db_unavailable"}


def test_openapi_lists_endpoints() -> None:
    spec = make(FakeDB()).get("/openapi.json").json()
    assert set(spec["paths"]) == {
        "/health",
        "/v1/catalog",
        "/v1/candles",
        "/v1/trades",
        "/v1/ashare/daily",
        "/v1/quality/results",
        "/v1/reconcile/daily",
        "/v1/universe",
        "/v1/index-members",
    }
    assert "400" in spec["paths"]["/v1/trades"]["get"]["responses"]


def test_cache_coalesces_concurrent_misses() -> None:
    cache = TTLCache(ttl=60, max_entries=8, max_bytes=1 << 20)
    started, release = threading.Event(), threading.Event()
    computed: list[int] = []

    def slow() -> bytes:
        computed.append(1)
        started.set()
        release.wait(5)
        return b"body"

    results: list[tuple[bytes, str]] = []
    first = threading.Thread(target=lambda: results.append(cache.get_or_compute("k", slow)))
    first.start()
    started.wait(5)
    others = [
        threading.Thread(target=lambda: results.append(cache.get_or_compute("k", slow))) for _ in range(5)
    ]
    for t in others:
        t.start()
    release.set()
    for t in [first, *others]:
        t.join()
    # 6 个同时到达的相同请求只计算一次
    assert len(computed) == 1
    assert {b for b, _ in results} == {b"body"}
    assert sorted(s for _, s in results).count("MISS") == 1
    assert cache.stats.coalesced + cache.stats.hits == 5
    assert cache._inflight == {}


def test_cache_compute_error_releases_key() -> None:
    cache = TTLCache(ttl=60, max_entries=8, max_bytes=1 << 20)

    def boom() -> bytes:
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        cache.get_or_compute("k", boom)
    assert cache.get_or_compute("k", lambda: b"ok") == (b"ok", "MISS")
    assert cache.get_or_compute("k", lambda: b"no") == (b"ok", "HIT")
    off = TTLCache(ttl=0, max_entries=8, max_bytes=1)
    assert off.get_or_compute("k", lambda: b"ok") == (b"ok", "MISS")


def test_server_timing_header() -> None:
    r = make(FakeDB()).get("/v1/candles", params=TRADES_Q)
    assert r.headers["server-timing"].startswith("app;dur=")
    assert float(r.headers["server-timing"].split("=")[1]) >= 0


def test_universe_endpoint_uses_pit() -> None:
    db = FakeDB({"FROM security_master_hist": [("sh.600000",), ("sz.000001",)]})
    c = make(db)
    body = c.get("/v1/universe", params={"date": "2020-01-02"}).json()
    assert body == {"date": "2020-01-02", "known_at": None, "count": 2, "codes": ["sh.600000", "sz.000001"]}
    sql, params, _ = db.calls[0]
    # 复用 pit.py 的双时态 SQL：取 known_from <= known_at 的最新一版
    assert "argMax(tuple(" in sql
    assert params["d"] == date(2020, 1, 2)
    body = c.get(
        "/v1/universe", params={"date": "2020-01-02", "known_at": "2026-01-01T08:00:00+08:00"}
    ).json()
    assert body["known_at"] == "2026-01-01T00:00:00.000Z"
    assert db.calls[-1][1]["known_at"] == datetime(2026, 1, 1, tzinfo=UTC)
    bad = c.get("/v1/universe", params={"date": "2020-13-01"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (400, "invalid_param")


def test_index_members_endpoint() -> None:
    db = FakeDB({"max(update_date)": [(date(2024, 6, 3),)], "update_date = {v:Date}": [("sh.600000",)]})
    c = make(db)
    body = c.get("/v1/index-members", params={"index": "zz500", "date": "2024-06-30"}).json()
    assert body == {
        "index": "zz500",
        "date": "2024-06-30",
        "version": "2024-06-03",
        "count": 1,
        "codes": ["sh.600000"],
    }
    assert db.calls[0][1] == {"i": "zz500", "d": date(2024, 6, 30)}
    empty = make(FakeDB({"max(update_date)": [(date(1970, 1, 1),)]}))
    body = empty.get("/v1/index-members", params={"index": "sz50", "date": "2000-01-01"}).json()
    assert (body["version"], body["count"]) == (None, 0)
    assert c.get("/v1/index-members", params={"index": "csi1000", "date": "2024-06-30"}).status_code == 400


def test_client_universe_and_index_members() -> None:
    from ticktrace.client import TickTraceClient

    db = FakeDB({"FROM security_master_hist": [("sh.600000",)], "max(update_date)": [(date(1970, 1, 1),)]})
    tt = TickTraceClient(http=make(db))
    assert tt.universe(date(2020, 1, 2), known_at="2026-01-01T00:00:00Z")["codes"] == ["sh.600000"]
    assert tt.index_members("hs300", "2020-01-02")["version"] is None
