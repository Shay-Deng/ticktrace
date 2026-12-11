"""智能体工具层对 ClickHouse 测试库的集成测试（design §14）。

验证真实数据库上的护栏：只读连接兜住写操作、超时被终止、强制 LIMIT、错误信息清洗；
以及新增的股票池、指数名单端点和经 MCP 调用的整条链路。每次运行用随机前缀，不与其他测试混在一起。
"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import Client

from ticktrace.agent.errors import AgentToolError
from ticktrace.agent.prom import Prometheus
from ticktrace.agent.server import build_server
from ticktrace.agent.sql_exec import SqlRunner, from_db_error
from ticktrace.agent.tools import TickTraceTools
from ticktrace.api.app import create_app
from ticktrace.api.db import ClickHouseDB
from ticktrace.api.errors import ApiError
from ticktrace.api.settings import ApiConfig
from ticktrace.ashare.master import INDEX_COLUMNS, MASTER_COLUMNS
from ticktrace.client import TickTraceClient
from ticktrace.config import ClickHouseConfig
from ticktrace.core import SCALE, Lineage, Side, Source, Trade
from ticktrace.store.clickhouse import connect, migrate
from ticktrace.store.rows import TRADE_COLUMNS, trade_rows

pytestmark = pytest.mark.integration

SFX = uuid.uuid4().hex[:8].upper()
INST = f"A{SFX}-USDT"
N_TRADES = 50
# 股票代码 bj.NNNNN0～2 只用于本次运行（满足代码格式校验）；指数名单日期取 1971～1979 年间的随机一天，
# 与其他测试的数据错开
PFX = f"bj.{random.randrange(100000):05d}"
VERSION = date(1971, 1, 1) + timedelta(days=random.randrange(3000))
T1 = datetime(2026, 1, 1, tzinfo=UTC)
T2 = datetime(2026, 6, 1, tzinfo=UTC)


@pytest.fixture(scope="module")
def ch() -> Any:
    migrate()
    c = connect()
    base_ms = int(datetime(2001, 2, 3, tzinfo=UTC).timestamp() * 1000)
    trades = [
        Trade("okx", INST, i, 100 * SCALE, SCALE, Side.BUY, base_ms + i, i, Lineage(Source.WS, "c", "f", i))
        for i in range(1, N_TRADES + 1)
    ]
    c.insert("trades", trade_rows(trades, "agent-test"), column_names=list(TRADE_COLUMNS))
    # 主表：0 一直在市；1 第一版无退市日，第二版（T2 才知道）退市日 2020-06-01；2 在 2021 年才上市
    master = [
        [f"{PFX}0", "a", 1, date(2000, 1, 1), None, 1, T1, "b", "r", 0],
        [f"{PFX}1", "b", 1, date(2000, 1, 1), None, 1, T1, "b", "r", 1],
        [f"{PFX}1", "b", 1, date(2000, 1, 1), date(2020, 6, 1), 0, T2, "b", "r", 2],
        [f"{PFX}2", "c", 1, date(2021, 1, 1), None, 1, T1, "b", "r", 3],
    ]
    c.insert("security_master_hist", master, column_names=list(MASTER_COLUMNS))
    members = [["hs300", VERSION, f"{PFX}{i}", "x", VERSION, "b", "r", i] for i in range(2)]
    c.insert("index_members", members, column_names=list(INDEX_COLUMNS))
    return c


def runner(timeout: int = 10) -> SqlRunner:
    cfg = ApiConfig(max_inflight=2, query_timeout=timeout)
    ch = ClickHouseConfig()
    return SqlRunner(ClickHouseDB(cfg, ch), database=ch.database, timeout=timeout)


def test_run_sql_counts_and_forced_limit(ch: Any) -> None:
    r = runner()
    out = r.run(f"SELECT count() AS n, sum(size) AS s FROM trades FINAL WHERE inst_id = '{INST}'", 10)
    assert out["columns"] == ["n", "s"]
    assert out["rows"] == [[N_TRADES, "50.00000000"]]
    # 原语句自带 LIMIT 1000，外层仍只返回 max_rows 行
    out = r.run(f"SELECT trade_id FROM trades WHERE inst_id = '{INST}' ORDER BY trade_id LIMIT 1000", 7)
    assert [row[0] for row in out["rows"]] == list(range(1, 8))
    assert (out["row_count"], out["truncated"]) == (7, True)
    out = r.run(f"SELECT trade_id FROM {ch.database}.trades WHERE inst_id = '{INST}'", 1000)
    assert (out["row_count"], out["truncated"]) == (N_TRADES, False)


def test_readonly_connection_blocks_writes_that_bypass_parser(ch: Any) -> None:
    db = runner().db
    assert isinstance(db, ClickHouseDB)
    for sql in (
        f"INSERT INTO trades SELECT * FROM trades WHERE inst_id = '{INST}'",
        "CREATE TABLE zz_agent_should_not_exist (x UInt8) ENGINE = Memory",
        "SELECT 1 SETTINGS readonly = 0",
    ):
        with pytest.raises(ApiError) as e:
            db.query_columns(sql, {})
        assert getattr(e.value.__cause__, "code", None) == 164
        assert from_db_error(e.value, 10, 1 << 30).code == "sql_rejected"
    assert db.query("EXISTS TABLE zz_agent_should_not_exist", {}) == [(0,)]


def test_timeout_is_enforced(ch: Any) -> None:
    with pytest.raises(AgentToolError) as e:
        runner(timeout=1).run("SELECT sleep(2)", 1)
    assert e.value.code == "timeout"
    assert "1 秒" in e.value.message


def test_sql_errors_are_cleaned(ch: Any) -> None:
    with pytest.raises(AgentToolError) as e:
        runner().run("SELECT pricee FROM trades", 1)
    msg = str(e.value)
    assert msg.startswith("[sql_error] UNKNOWN_IDENTIFIER")
    assert "pricee" in msg
    for leak in ("version", "8123", "http", ClickHouseConfig().password):
        assert leak not in msg
    with pytest.raises(AgentToolError) as e:
        runner().run("SELECT * FROM trades WHERE", 1)
    assert str(e.value).startswith("[sql_error] SYNTAX_ERROR")


def test_sql_schema_lists_only_whitelisted(ch: Any) -> None:
    out = runner().schema()
    assert ["trade_id", "UInt64"] in out["tables"]["trades"]
    assert "book_deltas" not in out["tables"]
    assert "dq_quarantine" not in out["tables"]


def api(cfg: ApiConfig | None = None) -> TestClient:
    conf = cfg or ApiConfig(cache_ttl=0.0)
    return TestClient(create_app(ClickHouseDB(conf), conf))


def mine(codes: list[str]) -> list[str]:
    return [c for c in codes if c.startswith(PFX)]


def test_universe_endpoint_point_in_time(ch: Any) -> None:
    c = api()
    body = c.get("/v1/universe", params={"date": "2020-12-31"}).json()
    assert mine(body["codes"]) == [f"{PFX}0"]
    assert body["count"] == len(body["codes"])
    # 站在 T1 和 T2 之间：还不知道 1 已退市
    body = c.get("/v1/universe", params={"date": "2020-12-31", "known_at": "2026-03-01T00:00:00Z"}).json()
    assert mine(body["codes"]) == [f"{PFX}0", f"{PFX}1"]
    assert body["known_at"] == "2026-03-01T00:00:00.000Z"
    body = c.get("/v1/universe", params={"date": "2021-01-01"}).json()
    assert mine(body["codes"]) == [f"{PFX}0", f"{PFX}2"]


def test_index_members_endpoint(ch: Any) -> None:
    c = api()
    later = (VERSION + timedelta(days=3)).isoformat()
    body = c.get("/v1/index-members", params={"index": "hs300", "date": later}).json()
    assert body["version"] == VERSION.isoformat()
    assert mine(body["codes"]) == [f"{PFX}0", f"{PFX}1"]
    before = c.get("/v1/index-members", params={"index": "hs300", "date": "1970-06-01"}).json()
    assert (before["version"], before["codes"]) == (None, [])
    bad = c.get("/v1/index-members", params={"index": "csi1000", "date": later})
    assert bad.status_code == 400


async def test_mcp_chain_on_real_database(ch: Any, tmp_path: Path) -> None:
    tools = TickTraceTools(
        TickTraceClient(http=api()),
        prom=Prometheus("http://127.0.0.1:1"),
        reports_dir=tmp_path,
        sql=runner(),
    )
    async with Client(build_server(tools)) as cl:
        r = await cl.call_tool("universe_asof", {"date": "2020-12-31", "codes": [f"{PFX}0", f"{PFX}1"]})
        assert r.structured_content is not None
        assert r.structured_content["checked"] == {f"{PFX}0": True, f"{PFX}1": False}
        sql = f"SELECT count() FROM trades FINAL WHERE inst_id = '{INST}'"
        r = await cl.call_tool("run_sql", {"sql": sql})
        assert r.structured_content is not None
        assert r.structured_content["rows"] == [[N_TRADES]]
        r = await cl.call_tool("run_sql", {"sql": f"ALTER TABLE trades DELETE WHERE inst_id = '{INST}'"})
        assert r.is_error
    assert ch.query(f"SELECT count() FROM trades WHERE inst_id = '{INST}'").result_rows == [(N_TRADES,)]
