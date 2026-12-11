"""MCP 工具层单元测试（design §14）：经 MCP 协议（进程内连接）调用每个工具，检查输入校验、输出、
错误信息和输出大小上限。查询服务用假数据库，Prometheus 用 httpx 的模拟传输。"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from clickhouse_connect.driver.exceptions import DatabaseError, OperationalError
from fastapi.testclient import TestClient
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp_types import CallToolResult, TextContent

from ticktrace import cli
from ticktrace.agent import commands
from ticktrace.agent.errors import AgentToolError, from_client
from ticktrace.agent.jsonsafe import fit, jsonable, size_of
from ticktrace.agent.prom import Prometheus, parse_threshold
from ticktrace.agent.server import Audit, build_server
from ticktrace.agent.sql_exec import SqlRunner, clean_message
from ticktrace.agent.tools import TickTraceTools
from ticktrace.api.app import create_app
from ticktrace.api.errors import ApiError
from ticktrace.api.settings import ApiConfig
from ticktrace.client import ApiError as ClientError
from ticktrace.client import TickTraceClient

from .test_api import FakeDB, trade_row

RULES: dict[str, Any] = {
    "status": "success",
    "data": {
        "groups": [
            {
                "name": "ticktrace-collector",
                "rules": [
                    {
                        "type": "alerting",
                        "name": "LatencyP99High",
                        "query": "histogram_quantile(0.99, sum by (le, inst) (rate(x[10m]))) > 1000",
                        "duration": 900,
                        "labels": {"severity": "warning"},
                        "annotations": {"summary": "延迟高"},
                        "state": "firing",
                        "alerts": [
                            {
                                "labels": {
                                    "alertname": "LatencyP99High",
                                    "inst": "BTC-USDT",
                                    "severity": "warning",
                                },
                                "annotations": {"summary": "BTC-USDT 延迟高"},
                                "state": "firing",
                                "activeAt": "2026-12-11T15:42:11Z",
                                "value": "1.937420941672523e+03",
                            }
                        ],
                    },
                    {
                        "type": "alerting",
                        "name": "CollectorDown",
                        "query": 'up{job="ticktrace-collector"} == 0',
                        "duration": 120,
                        "labels": {"severity": "critical"},
                        "annotations": {"summary": "采集进程不可达"},
                        "state": "inactive",
                        "alerts": [],
                    },
                    {"type": "recording", "name": "x:rate", "query": "rate(x[1m])"},
                ],
            }
        ]
    },
}


class FakeSqlDB:
    def __init__(self, result: tuple[list[str], list[Any]] | Exception = (["x"], [(1,)])) -> None:
        self.result = result
        self.calls: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    def query_columns(
        self, sql: str, params: Mapping[str, Any], settings: Mapping[str, Any] | None = None
    ) -> tuple[list[str], list[Any]]:
        self.calls.append((sql, dict(params), dict(settings or {})))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def ch_error(exc: Exception) -> ApiError:
    """模拟 ClickHouseDB：ClickHouse 异常包成 ApiError，原始异常放在 __cause__。"""
    try:
        raise ApiError(500, "internal", "服务内部错误") from exc
    except ApiError as wrapped:
        return wrapped


def prom_ok(body: dict[str, Any] = RULES) -> Prometheus:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/api/v1/rules"
        assert req.url.params["type"] == "alert"
        return httpx.Response(200, json=body)

    return Prometheus(
        "http://prom", http=httpx.Client(transport=httpx.MockTransport(handler), base_url="http://p")
    )


def prom_down() -> Prometheus:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused 127.0.0.1:19090")

    return Prometheus(
        "http://prom", http=httpx.Client(transport=httpx.MockTransport(handler), base_url="http://p")
    )


def api_client(db: FakeDB) -> TickTraceClient:
    cfg = ApiConfig(cache_ttl=0.0, cache_entries=16, cache_max_bytes=1 << 20)
    http = TestClient(create_app(db, cfg), raise_server_exceptions=False)
    return TickTraceClient(http=http, max_retries=0, sleep=lambda _: None)


def make_server(
    tmp_path: Path,
    db: FakeDB | None = None,
    *,
    sql: FakeSqlDB | None = None,
    prom: Prometheus | None = None,
    api: TickTraceClient | None = None,
    max_bytes: int = 64 * 1024,
    no_sql: bool = False,
) -> MCPServer:
    runner = None if no_sql else SqlRunner(sql or FakeSqlDB(), database="ticktrace", timeout=10)
    tools = TickTraceTools(
        api or api_client(db or FakeDB()),
        prom=prom or prom_ok(),
        reports_dir=tmp_path / "reports",
        sql=runner,
        max_output_bytes=max_bytes,
    )
    return build_server(tools, Audit(tmp_path / "audit.jsonl"))


async def call(server: MCPServer, name: str, args: dict[str, Any] | None = None) -> CallToolResult:
    async with Client(server) as c:
        return await c.call_tool(name, args or {})


def text(r: CallToolResult) -> str:
    block = r.content[0]
    assert isinstance(block, TextContent)
    return block.text


def ok(r: CallToolResult) -> dict[str, Any]:
    assert not r.is_error, text(r)
    assert r.structured_content is not None
    return dict(r.structured_content)


def err(r: CallToolResult) -> str:
    """错误文本，去掉 SDK 加的前缀 `Error executing tool 名字: `。"""
    assert r.is_error
    return re.sub(r"^Error executing tool \w+: ", "", text(r))


TOOLS = {
    "catalog",
    "get_candles",
    "get_trades",
    "get_ashare_daily",
    "universe_asof",
    "index_members_asof",
    "daily_report",
    "quality_results",
    "reconcile_status",
    "active_alerts",
    "sql_schema",
    "run_sql",
    "host_power_log",
}


async def test_tools_listed_read_only_with_constraints(tmp_path: Path) -> None:
    async with Client(make_server(tmp_path)) as c:
        listed = {t.name: t for t in (await c.list_tools()).tools}
    assert set(listed) == TOOLS
    for t in listed.values():
        assert t.annotations is not None
        assert t.annotations.read_only_hint is True
        assert t.annotations.destructive_hint is False
        assert t.description
    trades = listed["get_trades"].input_schema["properties"]
    assert trades["max_rows"]["maximum"] == 1000
    assert trades["inst_id"]["pattern"].startswith("^[A-Z0-9]")
    idx = listed["index_members_asof"].input_schema["properties"]["index"]
    assert idx["enum"] == ["hs300", "zz500", "sz50"]
    assert listed["run_sql"].input_schema["properties"]["sql"]["maxLength"] == 8000


CANDLE = (Decimal("100.5"), Decimal("110"), Decimal("99"), Decimal("105"), Decimal("1.25"), 7, 1, 7)


async def test_get_candles_summary_over_full_range(tmp_path: Path) -> None:
    rows = [
        (datetime(2026, 12, 9, 0, 0, tzinfo=UTC), *CANDLE),
        (
            datetime(2026, 12, 9, 0, 1, tzinfo=UTC),
            *map(Decimal, ("105", "120.1", "104", "118", "0.75")),
            3,
            8,
            10,
        ),
        (
            datetime(2026, 12, 9, 0, 2, tzinfo=UTC),
            *map(Decimal, ("118", "119", "98.5", "101", "2")),
            5,
            11,
            15,
        ),
    ]
    db = FakeDB({"FROM candles_1m FINAL": rows})
    args = {
        "inst_id": "BTC-USDT",
        "start": "2026-12-09T00:00:00Z",
        "end": "2026-12-10T00:00:00Z",
        "max_rows": 2,
    }
    out = ok(await call(make_server(tmp_path, db), "get_candles", args))
    assert out["summary"] == {
        "bars": 3,
        "first_ts": "2026-12-09T00:00:00Z",
        "last_ts": "2026-12-09T00:02:00Z",
        "open": "100.5",
        "close": "101",
        "high": "120.1",
        "low": "98.5",
        "volume": "4.00",
        "trades": 15,
    }
    assert (out["row_count"], out["truncated"], len(out["rows"])) == (2, True, 2)
    assert out["query"]["start"] == "2026-12-09T00:00:00Z"


async def test_get_candles_empty_and_bad_args(tmp_path: Path) -> None:
    server = make_server(tmp_path)
    args = {"inst_id": "BTC-USDT", "start": "2026-12-09T00:00:00Z", "end": "2026-12-10T00:00:00Z"}
    out = ok(await call(server, "get_candles", args))
    assert (out["summary"], out["rows"], out["truncated"]) == ({"bars": 0}, [], False)
    # 参数不合规：被 JSON Schema 校验拦下，不会发到查询服务
    msg = err(await call(server, "get_candles", {**args, "inst_id": "btc; drop"}))
    assert "inst_id" in msg
    assert "pattern" in msg
    msg = err(await call(server, "get_candles", {**args, "max_rows": 100_000}))
    assert "max_rows" in msg
    msg = err(await call(server, "get_candles", {**args, "start": "昨天"}))
    assert "start" in msg


async def test_get_trades_takes_first_rows_only(tmp_path: Path) -> None:
    db = FakeDB({"FROM trades FINAL": [trade_row(i) for i in range(4)]})
    args = {
        "inst_id": "BTC-USDT",
        "start": "2026-12-08T00:00:00Z",
        "end": "2026-12-08T01:00:00Z",
        "max_rows": 2,
    }
    out = ok(await call(make_server(tmp_path, db), "get_trades", args))
    assert [r["trade_id"] for r in out["rows"]] == [1000, 1001]
    assert out["truncated"] is True
    assert "run_sql" in out["note"]
    assert out["rows"][0]["price"] == "98000.10000000"
    # 每页取 max_rows + 1 笔，判断后面还有就不再翻页
    assert len(db.calls) == 1
    assert db.calls[0][1]["limit"] == 4


async def test_range_too_large_is_clear(tmp_path: Path) -> None:
    args = {"inst_id": "BTC-USDT", "start": "2026-12-01T00:00:00Z", "end": "2026-12-09T00:00:00Z"}
    msg = err(await call(make_server(tmp_path), "get_trades", args))
    assert msg.startswith("[range_too_large]")
    assert "7 天" in msg


async def test_get_ashare_daily(tmp_path: Path) -> None:
    row = (date(2021, 6, 23), *[Decimal("1.5")] * 5, 100, Decimal("150"), 1, 0)
    # 复权查询也含 "FROM ashare_daily FINAL"，先按 LEFT JOIN 匹配
    db = FakeDB({"LEFT JOIN": [], "FROM ashare_daily FINAL": [row]})
    args = {"code": "sh.601012", "start": "2021-06-01", "end": "2021-06-30"}
    out = ok(await call(make_server(tmp_path, db), "get_ashare_daily", args))
    assert out["rows"][0]["close"] == "1.5"
    assert (out["row_count"], out["truncated"]) == (1, False)
    out = ok(await call(make_server(tmp_path, db), "get_ashare_daily", {**args, "adjust": "hfq"}))
    assert out["query"]["adjust"] == "hfq"
    assert "a.back_factor AS factor" in db.calls[-1][0]
    assert "code" in err(
        await call(make_server(tmp_path, db), "get_ashare_daily", {**args, "code": "600519"})
    )


async def test_universe_asof(tmp_path: Path) -> None:
    db = FakeDB({"FROM security_master_hist": [("sh.600000",), ("sh.600001",), ("sz.000001",)]})
    args = {"date": "2020-01-02", "codes": ["sh.600001", "sh.688999"], "max_codes": 2}
    out = ok(await call(make_server(tmp_path, db), "universe_asof", args))
    assert out["count"] == 3
    assert out["codes"] == ["sh.600000", "sh.600001"]
    assert out["truncated"] is True
    assert out["checked"] == {"sh.600001": True, "sh.688999": False}
    _, params, _ = db.calls[0]
    assert params["d"] == date(2020, 1, 2)
    # 不给 known_at 时用"目前知道的全部信息"
    assert params["known_at"].year == 2200
    out = ok(
        await call(make_server(tmp_path, db), "universe_asof", {**args, "known_at": "2026-12-10T00:00:00"})
    )
    assert out["known_at"] == "2026-12-10T00:00:00.000Z"
    assert db.calls[-1][1]["known_at"] == datetime(2026, 12, 10, tzinfo=UTC)
    msg = err(
        await call(make_server(tmp_path, db), "universe_asof", {"date": "2020-01-02", "codes": ["x"] * 51})
    )
    assert "codes" in msg


async def test_index_members_asof(tmp_path: Path) -> None:
    db = FakeDB(
        {
            "max(update_date)": [(date(2024, 6, 3),)],
            "update_date = {v:Date}": [("sh.600000",), ("sz.000001",)],
        }
    )
    out = ok(
        await call(make_server(tmp_path, db), "index_members_asof", {"index": "hs300", "date": "2024-06-30"})
    )
    assert out == {
        "index": "hs300",
        "date": "2024-06-30",
        "version": "2024-06-03",
        "count": 2,
        "codes": ["sh.600000", "sz.000001"],
        "truncated": False,
    }
    # 没有任何一版名单：max() 返回 1970-01-01
    empty = FakeDB({"max(update_date)": [(date(1970, 1, 1),)]})
    out = ok(
        await call(
            make_server(tmp_path, empty), "index_members_asof", {"index": "sz50", "date": "2019-01-01"}
        )
    )
    assert (out["version"], out["count"], out["codes"]) == (None, 0, [])
    assert "没有" in out["note"]
    msg = err(
        await call(
            make_server(tmp_path, db), "index_members_asof", {"index": "csi1000", "date": "2024-06-30"}
        )
    )
    assert "index" in msg


def write_report(tmp_path: Path, day: str) -> dict[str, Any]:
    doc = {
        "generated_at": "2026-12-09T03:00:00+00:00",
        "commit": "0123456789abcdef",
        "day": day,
        "reconcile": [
            {"inst_id": "BTC-USDT", "passed": 1, "completeness": 1.0, "ws_completeness": 0.99, "missing": 3}
        ],
        "quality": [
            {"rule": "a", "severity": "error", "target": "trades", "checked": 10, "failed": 0, "passed": 1},
            {"rule": "b", "severity": "warn", "target": "trades", "checked": 10, "failed": 2, "passed": 0},
        ],
    }
    d = tmp_path / "reports"
    d.mkdir(exist_ok=True)
    (d / f"{day}.json").write_text(json.dumps(doc), encoding="utf-8")
    return doc


async def test_daily_report(tmp_path: Path) -> None:
    doc = write_report(tmp_path, "2026-12-08")
    out = ok(await call(make_server(tmp_path), "daily_report", {"day": "2026-12-08"}))
    assert out["report"] == doc
    s = out["summary"]
    assert (s["day"], s["commit"], s["quality_rules"]) == ("2026-12-08", "0123456789", 2)
    assert s["reconcile"] == [
        {"inst_id": "BTC-USDT", "passed": True, "completeness": 1.0, "ws_completeness": 0.99, "missing": 3}
    ]
    assert s["quality_failed"] == [{"target": "trades", "rule": "b", "severity": "warn", "failed": 2}]
    msg = err(await call(make_server(tmp_path), "daily_report", {"day": "2026-12-09"}))
    assert msg == "[not_found] 没有 2026-12-09 的日报。已有日报（最近 10 个）：2026-12-08"
    # 日期参数先过类型校验，路径穿越写法进不来
    assert "day" in err(await call(make_server(tmp_path), "daily_report", {"day": "../../etc/passwd"}))


async def test_daily_report_unreadable(tmp_path: Path) -> None:
    d = tmp_path / "reports"
    d.mkdir()
    (d / "2026-12-08.json").write_text("{坏的", encoding="utf-8")
    msg = err(await call(make_server(tmp_path), "daily_report", {"day": "2026-12-08"}))
    assert msg.startswith("[service_unavailable]")
    assert str(tmp_path) not in msg


async def test_quality_results(tmp_path: Path) -> None:
    ts = datetime(2026, 12, 10, 20, 0, tzinfo=UTC)
    rows = [
        (ts, "run1", "r1", "null_value", "error", "trades", "s", 10, 0, 1, 1.5, "{}"),
        (ts, "run1", "r2", "price_jump", "warn", "trades", "s", 10, 3, 0, 1.5, "{}"),
    ]
    db = FakeDB({"FROM dq_results": rows})
    out = ok(await call(make_server(tmp_path, db), "quality_results", {"target": "trades", "max_rows": 5}))
    assert (out["row_count"], out["failed_rows"], out["failed_rules"]) == (2, 1, ["trades.r2"])
    assert db.calls[0][1]["target"] == "trades"
    assert "rule" in err(await call(make_server(tmp_path, db), "quality_results", {"rule": "a b"}))


def reconcile_row(inst: str, passed: int) -> tuple[Any, ...]:
    ranges = json.dumps({"count": 1, "ranges": [[5, 7]]})
    head = (date(2026, 12, 8), "okx", inst, 10, 10, 7, 9, Decimal("1.5"), Decimal("1.5"), 1, 10, 1, 10)
    return (*head, 3, 0, 0, ranges, 0.7, 0.9, 1.0, passed, datetime(2026, 12, 9, tzinfo=UTC))


async def test_reconcile_status(tmp_path: Path) -> None:
    db = FakeDB({"FROM reconcile_daily FINAL": [reconcile_row("BTC-USDT", 1), reconcile_row("ETH-USDT", 0)]})
    out = ok(
        await call(
            make_server(tmp_path, db), "reconcile_status", {"start": "2026-12-08", "end": "2026-12-08"}
        )
    )
    assert (out["row_count"], out["passed"], out["failed"]) == (2, 1, 1)
    assert out["rows"][0]["missing_ranges"] == {"count": 1, "ranges": [[5, 7]]}
    assert out["rows"][0]["completeness"] == 1.0
    msg = err(
        await call(
            make_server(tmp_path, db), "reconcile_status", {"start": "2020-01-01", "end": "2026-12-08"}
        )
    )
    assert msg.startswith("[range_too_large]")


async def test_active_alerts(tmp_path: Path) -> None:
    out = ok(await call(make_server(tmp_path), "active_alerts"))
    assert (out["firing"], out["pending"], out["rules_total"]) == (1, 0, 2)
    a = out["alerts"][0]
    assert a == {
        "alert": "LatencyP99High",
        "state": "firing",
        "severity": "warning",
        "labels": {"inst": "BTC-USDT"},
        "value": 1937.421,
        "threshold": {"op": ">", "value": 1000},
        "for_s": 900,
        "active_at": "2026-12-11T15:42:11Z",
        "summary": "BTC-USDT 延迟高",
    }
    assert "rules" not in out
    out = ok(await call(make_server(tmp_path), "active_alerts", {"include_rules": True}))
    down = next(r for r in out["rules"] if r["alert"] == "CollectorDown")
    assert (down["threshold"], down["for_s"], down["state"]) == ({"op": "==", "value": 0}, 120, "inactive")


async def test_active_alerts_prometheus_down(tmp_path: Path) -> None:
    msg = err(await call(make_server(tmp_path, prom=prom_down()), "active_alerts"))
    assert msg == "[service_unavailable] Prometheus 不可用，暂时取不到告警"
    bad = prom_ok({"status": "error", "error": "x"})
    assert err(await call(make_server(tmp_path, prom=bad), "active_alerts")).startswith(
        "[service_unavailable]"
    )


def test_parse_threshold() -> None:
    assert parse_threshold("rate(x[5m]) > 0") == {"op": ">", "value": 0}
    assert parse_threshold("x >= 0.999\n") == {"op": ">=", "value": 0.999}
    assert parse_threshold("x < -1e3") == {"op": "<", "value": -1000}
    assert parse_threshold("absent(up)") is None


async def test_catalog(tmp_path: Path) -> None:
    out = ok(await call(make_server(tmp_path), "catalog"))
    assert out == {"crypto": [], "ashare": []}


async def test_query_service_down_hides_address(tmp_path: Path) -> None:
    def refuse(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connect to 10.1.2.3:18000 refused")

    http = httpx.Client(transport=httpx.MockTransport(refuse), base_url="http://10.1.2.3:18000")
    api = TickTraceClient(http=http, max_retries=0)
    msg = err(await call(make_server(tmp_path, api=api), "catalog"))
    assert msg == "[service_unavailable] 查询服务不可用，请确认 `ticktrace api serve` 已启动"
    assert "10.1.2.3" not in msg


def test_client_error_mapping() -> None:
    cases = [
        (
            ClientError(400, "invalid_param", "请求参数不合法", [{"loc": "query.x", "msg": "bad"}]),
            "invalid_argument",
        ),
        (ClientError(503, "overloaded", "x"), "service_unavailable"),
        (ClientError(503, "db_unavailable", "x"), "service_unavailable"),
        (ClientError(504, "db_timeout", "x"), "timeout"),
        (ClientError(500, "internal", "SELECT secret FROM x"), "internal"),
    ]
    for exc, code in cases:
        f = from_client(exc)
        assert f.code == code
        assert "secret" not in str(f)
    assert "query.x: bad" in str(from_client(cases[0][0]))


async def test_run_sql_wraps_limit_and_settings(tmp_path: Path) -> None:
    db = FakeSqlDB((["inst_id", "n"], [("BTC-USDT", 5), ("ETH-USDT", 3), ("X-USDT", 1)]))
    args = {"sql": "SELECT inst_id, count() AS n FROM trades FINAL GROUP BY inst_id;", "max_rows": 2}
    out = ok(await call(make_server(tmp_path, sql=db), "run_sql", args))
    assert out["columns"] == ["inst_id", "n"]
    assert out["rows"] == [["BTC-USDT", 5], ["ETH-USDT", 3]]
    assert (out["row_count"], out["truncated"], out["tables"]) == (2, True, ["trades"])
    sql, params, settings = db.calls[0]
    assert (
        sql == "SELECT * FROM (\nSELECT inst_id, count() AS n FROM trades FINAL GROUP BY inst_id\n) LIMIT 3"
    )
    assert params == {}
    assert settings == {
        "max_execution_time": 10,
        "max_memory_usage": 1 << 30,
        "max_result_rows": 3,
        "result_overflow_mode": "break",
    }


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE trades",
        "INSERT INTO trades SELECT * FROM trades",
        "SELECT 1; DROP TABLE trades",
        "SELECT * FROM system.users",
        "SELECT * FROM trades SETTINGS max_execution_time = 3600",
        "SELECT file('/etc/passwd')",
    ],
)
async def test_run_sql_rejects_before_database(tmp_path: Path, sql: str) -> None:
    db = FakeSqlDB()
    msg = err(await call(make_server(tmp_path, sql=db), "run_sql", {"sql": sql}))
    assert msg.startswith("[sql_rejected]")
    assert db.calls == []


async def test_run_sql_arg_limits(tmp_path: Path) -> None:
    server = make_server(tmp_path)
    assert "max_rows" in err(await call(server, "run_sql", {"sql": "SELECT 1", "max_rows": 5000}))
    assert "sql" in err(await call(server, "run_sql", {"sql": ""}))
    assert "sql" in err(await call(server, "run_sql", {"sql": "SELECT " + "1" * 9000}))


CH_URL_ERROR = (
    "HTTPDriver for http://ticktrace:secret@clickhouse:8123 received ClickHouse error code 47\n"
    " Code: 47. DB::Exception: Unknown expression identifier `pricee` in scope SELECT pricee FROM "
    "ticktrace.trades. Maybe you meant: ['price']. (UNKNOWN_IDENTIFIER) (version 25.8.33.6 (official build))"
)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (
            DatabaseError(CH_URL_ERROR, code=47),
            "[sql_error] UNKNOWN_IDENTIFIER：Unknown expression identifier",
        ),
        (DatabaseError("Code: 159. DB::Exception: Timeout exceeded", code=159), "[timeout] 查询超过 10 秒"),
        (DatabaseError("Code: 160. too slow", code=160), "[timeout]"),
        (DatabaseError("Code: 241. memory", code=241), "[resource_limit] 查询超过内存上限 1024 MiB"),
        (DatabaseError("Code: 164. ticktrace: readonly", code=164), "[sql_rejected] 数据库拒绝了写操作"),
        (
            DatabaseError(
                "Code: 107. DB::ErrnoException: Cannot open /var/lib/clickhouse/user_files/x", code=107
            ),
            "[sql_error] 查询失败（ClickHouse 错误码 107）",
        ),
        (OperationalError("connection refused clickhouse:8123"), "[service_unavailable] ClickHouse 不可用"),
        (
            DatabaseError(
                "Code: 181. DB::Exception: Storage MergeTree doesn't support FINAL. (ILLEGAL_FINAL)", code=181
            ),
            "[sql_error] ILLEGAL_FINAL：Storage MergeTree doesn't support FINAL",
        ),
    ],
)
async def test_run_sql_database_errors(tmp_path: Path, exc: Exception, expected: str) -> None:
    db = FakeSqlDB(ch_error(exc))
    msg = err(await call(make_server(tmp_path, sql=db), "run_sql", {"sql": "SELECT pricee FROM trades"}))
    assert msg.startswith(expected)
    for leak in ("secret", "8123", "version", "/var/lib", "http://", "official build"):
        assert leak not in msg


async def test_run_sql_overloaded(tmp_path: Path) -> None:
    db = FakeSqlDB(ApiError(503, "overloaded", "查询并发已满"))
    msg = err(await call(make_server(tmp_path, sql=db), "run_sql", {"sql": "SELECT 1"}))
    assert msg == "[service_unavailable] 同时执行的查询已达上限，请稍后重试"


def test_clean_message() -> None:
    msg = clean_message(CH_URL_ERROR)
    assert msg.startswith("Unknown expression identifier `pricee`")
    assert "version" not in msg
    assert (
        clean_message("DB::Exception: cannot read /var/lib/clickhouse/x.bin, see")
        == "cannot read <路径>, see"
    )
    assert clean_message("plain text Stack trace: 0. foo") == "plain text"
    assert len(clean_message("DB::Exception: " + "x" * 1000)) == 300
    assert clean_message("DB::Exception: see https://clickhouse.com/x") == "see <url>"


async def test_unexpected_error_hides_details(tmp_path: Path) -> None:
    db = FakeSqlDB(RuntimeError("password=hunter2 host=10.0.0.5"))
    msg = err(await call(make_server(tmp_path, sql=db), "run_sql", {"sql": "SELECT 1"}))
    assert msg == "[internal] 工具内部错误，详情只写服务日志"
    audit = [json.loads(x) for x in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert audit[-1]["tool"] == "run_sql"
    assert audit[-1]["outcome"] == "internal"


async def test_output_size_limited(tmp_path: Path) -> None:
    rows = [(i, "x" * 100) for i in range(500)]
    db = FakeSqlDB((["i", "s"], rows))
    server = make_server(tmp_path, sql=db, max_bytes=8 * 1024)
    r = await call(server, "run_sql", {"sql": "SELECT i, s FROM trades", "max_rows": 1000})
    out = ok(r)
    assert out["truncated"] is True
    assert out["output_limited"] is True
    assert 0 < len(out["rows"]) < 500
    assert out["rows_shown"] == len(out["rows"])
    assert len(text(r).encode()) <= 8 * 1024
    assert "8 KiB" in out["note"]


async def test_sql_schema(tmp_path: Path) -> None:
    db = FakeSqlDB(
        (
            ["table", "name", "type", "engine"],
            [
                ("collector_events", "ts", "DateTime64(6, 'UTC')", "MergeTree"),
                ("gaps", "inst_id", "String", "ReplacingMergeTree"),
                ("trades", "price", "Decimal", "ReplacingMergeTree"),
            ],
        )
    )
    out = ok(await call(make_server(tmp_path, sql=db), "sql_schema"))
    assert out["tables"] == {
        "collector_events": [["ts", "DateTime64(6, 'UTC')"]],
        "gaps": [["inst_id", "String"]],
        "trades": [["price", "Decimal"]],
    }
    assert out["final"] == ["gaps", "trades"]
    assert out["database"] == "ticktrace"
    sql, params, _ = db.calls[0]
    assert "system.columns" in sql
    assert params["db"] == "ticktrace"
    assert "trades" in params["tables"]
    assert "book_deltas" not in params["tables"]
    empty = FakeSqlDB((["table", "name", "type", "engine"], []))
    assert err(await call(make_server(tmp_path, sql=empty), "sql_schema")).startswith("[internal]")
    down = FakeSqlDB(ch_error(OperationalError("down")))
    assert err(await call(make_server(tmp_path, sql=down), "sql_schema")).startswith("[service_unavailable]")


async def test_sql_disabled(tmp_path: Path) -> None:
    server = make_server(tmp_path, no_sql=True)
    assert (
        err(await call(server, "run_sql", {"sql": "SELECT 1"}))
        == "[service_unavailable] 本服务启动时关闭了 run_sql"
    )
    assert err(await call(server, "sql_schema")).startswith("[service_unavailable]")


async def test_audit_log(tmp_path: Path) -> None:
    server = make_server(tmp_path)
    ok(await call(server, "run_sql", {"sql": "SELECT 1"}))
    err(await call(server, "run_sql", {"sql": "DROP TABLE trades"}))
    lines = [json.loads(x) for x in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert [(x["tool"], x["outcome"]) for x in lines] == [("run_sql", "ok"), ("run_sql", "sql_rejected")]
    assert lines[1]["args"] == {"sql": "DROP TABLE trades", "max_rows": 100}
    assert lines[0]["ms"] >= 0


class Opaque:
    def __str__(self) -> str:
        return "opaque"


def test_jsonable_and_fit() -> None:
    v = jsonable(
        {
            "d": Decimal("1.50"),
            "t": datetime(2026, 1, 1, tzinfo=UTC),
            "n": datetime.fromisoformat("2026-01-01T00:00:00"),
            "day": date(2026, 1, 2),
            "f": float("nan"),
            "b": b"ab",
            "s": {1},
            "o": Opaque(),
        }
    )
    assert v["d"] == "1.50"
    assert v["t"] == v["n"] == "2026-01-01T00:00:00Z"
    assert (v["day"], v["f"], v["b"], v["s"], v["o"]) == ("2026-01-02", "nan", "ab", [1], "opaque")
    small = {"rows": [1, 2]}
    assert fit(small, "rows", 1000) is small
    assert fit({"rows": "x" * 2000}, "rows", 100) == {"rows": "x" * 2000}
    big = fit({"rows": list(range(1000))}, "rows", 500)
    assert size_of(big) <= 500
    assert big["truncated"] is True


def test_cli_registers_mcp_and_builds_server(tmp_path: Path) -> None:
    args = cli.build_parser().parse_args(["mcp", "serve", "--no-sql", "--reports-dir", str(tmp_path)])
    assert args.handler is commands._serve
    server = commands.build(args)
    assert isinstance(server, MCPServer)
    full = argparse.Namespace(
        api_url="http://127.0.0.1:1",
        prom_url="http://127.0.0.1:2",
        reports_dir=None,
        sql_timeout=3,
        no_sql=False,
        audit_log=str(tmp_path / "a.jsonl"),
    )
    assert isinstance(commands.build(full), MCPServer)


def test_agent_tool_error_text() -> None:
    e = AgentToolError("not_found", "没有")
    assert (str(e), e.code, e.message) == ("[not_found] 没有", "not_found", "没有")


async def test_stdio_server_process(tmp_path: Path) -> None:
    """真实子进程：`ticktrace mcp serve` 走 stdio，stdout 只有协议消息，日志写 stderr。"""
    import sys

    from mcp import StdioServerParameters

    write_report(tmp_path, "2026-12-08")
    cmd = ["-m", "ticktrace.cli", "mcp", "serve", "--no-sql", "--api-url", "http://127.0.0.1:9"]
    params = StdioServerParameters(
        command=sys.executable, args=[*cmd, "--reports-dir", str(tmp_path / "reports")]
    )
    async with Client(params) as c:
        names = {t.name for t in (await c.list_tools()).tools}
        assert names == TOOLS
        out = ok(await c.call_tool("daily_report", {"day": "2026-12-08"}))
        assert out["summary"]["day"] == "2026-12-08"
        msg = err(await c.call_tool("catalog", {}))
        assert msg.startswith("[service_unavailable]")


@pytest.mark.parametrize(
    ("exc", "hint"),
    [
        (
            DatabaseError("Code: 181. DB::Exception: Storage MergeTree doesn't support FINAL.", code=181),
            "去掉 FINAL",
        ),
        (DatabaseError(CH_URL_ERROR, code=47), "用 sql_schema 查列名"),
        (
            DatabaseError(
                "Code: 53. DB::Exception: Cannot convert string '2026-12-11T00:00:00Z' "
                "to type DateTime64(3, 'UTC')",
                code=53,
            ),
            "'2025-01-01 00:00:00'",
        ),
    ],
)
async def test_run_sql_error_hints(tmp_path: Path, exc: Exception, hint: str) -> None:
    db = FakeSqlDB(ch_error(exc))
    msg = err(await call(make_server(tmp_path, sql=db), "run_sql", {"sql": "SELECT 1 FROM trades"}))
    assert "改法：" in msg
    assert hint in msg
