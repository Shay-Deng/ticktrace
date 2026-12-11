"""查询服务对 ClickHouse 测试库的集成测试（design §13）。

每次运行用随机的交易对、代码和表名后缀，不与其他测试或上次运行的数据混在一起。
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ticktrace.api.app import create_app
from ticktrace.api.db import ClickHouseDB
from ticktrace.api.errors import ApiError
from ticktrace.api.settings import ApiConfig
from ticktrace.client import TickTraceClient
from ticktrace.core import SCALE, Lineage, Side, Source, Trade
from ticktrace.store.clickhouse import connect, migrate
from ticktrace.store.rows import TRADE_COLUMNS, trade_rows

pytestmark = pytest.mark.integration

DAY = datetime(2001, 1, 3, tzinfo=UTC)
DAY_MS = int(DAY.timestamp() * 1000)
N_TRADES = 2500
N_DUPS = 100
N_DAYS = 30
N_ADJ = 25


class Data:
    def __init__(self) -> None:
        sfx = uuid.uuid4().hex[:8].upper()
        self.inst = f"Q{sfx}-USDT"
        self.code = f"sh.9{int(sfx[:5], 16) % 100000:05d}"
        self.target = f"zzapi_{sfx.lower()}"


def _trade(i: int, source: Source) -> Trade:
    lin = Lineage(source, "test-conn", f"okx/test/{i}", i)
    return Trade("okx", D.inst, i, (100 + i % 7) * SCALE, SCALE // 2, Side.BUY, DAY_MS + i * 10, i, lin)


D = Data()


@pytest.fixture(scope="module")
def ch() -> Any:
    migrate()
    c = connect()
    # 成交：2,500 笔，其中前 100 笔再以 rest 来源写一份，FINAL 后只剩实时那份
    c.insert(
        "trades",
        trade_rows([_trade(i, Source.WS) for i in range(1, N_TRADES + 1)], "t-ws"),
        list(TRADE_COLUMNS),
    )
    dups = trade_rows([_trade(i, Source.REST) for i in range(1, N_DUPS + 1)], "t-rest")
    c.insert("trades", dups, column_names=list(TRADE_COLUMNS))
    # K 线：从 DAY 起连续 1,500 分钟
    one = Decimal("1.00000000")
    candles = [
        ["okx", D.inst, DAY + timedelta(minutes=m), one, one, one, one, Decimal(m), m, m, m]
        for m in range(1500)
    ]
    cols = [
        "exchange",
        "inst_id",
        "ts",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "trades",
        "first_id",
        "last_id",
    ]
    c.insert("candles_1m", candles, column_names=cols)
    # A 股：30 天日线，前 25 天有复权
    d0 = date(2001, 1, 1)
    daily, adj = [], []
    for k in range(N_DAYS):
        d = d0 + timedelta(days=k)
        px = Decimal(10 + k)
        daily.append(
            [D.code, d, px, px, px, px, px, 1000 + k, px * 1000, 1, 0, None, None, "baostock", "b", "f", k, 1]
        )
        if k < N_ADJ:
            f, b = Decimal("0.5"), Decimal("2")
            adj.append([D.code, d, f, b, *[px * f] * 4, *[px * b] * 4])
    dcols = [
        "code",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "preclose",
        "volume",
        "amount",
        "trade_status",
        "is_st",
    ]
    dcols += ["vendor_qfq_close", "vendor_hfq_close", "source", "batch_id", "raw_file", "raw_offset", "ver"]
    c.insert("ashare_daily", daily, column_names=dcols)
    acols = ["code", "trade_date", "fore_factor", "back_factor"]
    acols += [f"{p}_{x}" for p in ("qfq", "hfq") for x in ("open", "high", "low", "close")]
    c.insert("ashare_daily_adj", adj, column_names=acols)
    # 质量结果：5 次运行，第 2、4 次未通过
    t0 = datetime(2001, 1, 3, 1, tzinfo=UTC)
    dq = [
        [
            f"run{k}",
            "r",
            "null_value",
            "error",
            D.target,
            "s",
            10,
            k % 2,
            int(k % 2 == 0),
            1.0,
            t0 + timedelta(minutes=k),
        ]
        for k in range(5)
    ]
    qcols = ["run_id", "rule", "kind", "severity", "target", "scope", "checked_rows", "failed_rows", "passed"]
    c.insert("dq_results", dq, column_names=[*qcols, "duration_ms", "started_at"])
    rec = [[date(2001, 1, 3) + timedelta(days=k), "okx", D.inst, 100, 100, int(k != 1), t0] for k in range(3)]
    c.insert(
        "reconcile_daily",
        rec,
        column_names=[
            "trade_date",
            "exchange",
            "inst_id",
            "archive_count",
            "db_count",
            "passed",
            "checked_at",
        ],
    )
    return c


def sdk(**cfg: Any) -> TickTraceClient:
    conf = ApiConfig(**{"cache_ttl": 0.0, **cfg})
    return TickTraceClient(http=TestClient(create_app(ClickHouseDB(conf), conf)))


def test_trades_full_day_matches_final(ch: Any) -> None:
    tt = sdk()
    got = list(tt.trades(D.inst, DAY, DAY + timedelta(days=1), page_size=1000))
    ids = [t["trade_id"] for t in got]
    expect = ch.query(
        "SELECT trade_id FROM trades FINAL WHERE inst_id = {i:String} ORDER BY trade_id",
        parameters={"i": D.inst},
    ).result_rows
    assert ids == [r[0] for r in expect]
    assert len(ids) == len(set(ids)) == N_TRADES
    # 重复写入的前 100 笔，FINAL 后保留实时来源
    assert {t["source"] for t in got[:N_DUPS]} == {"ws"}
    assert got[0]["price"] == "101.00000000"
    assert got[0]["exch_ts"] == "2001-01-03T00:00:00.010Z"
    assert (tt.requests, tt.retries) == (3, 0)


def test_trades_time_window_and_lineage(ch: Any) -> None:
    tt = sdk()
    start = DAY + timedelta(seconds=1)
    got = list(tt.trades(D.inst, start, start + timedelta(seconds=1), lineage=True))
    assert [t["trade_id"] for t in got] == list(range(100, 200))
    assert got[0]["raw_file"] == "okx/test/100"


def test_candles_one_day(ch: Any) -> None:
    got = list(sdk().candles(D.inst, DAY, DAY + timedelta(days=1), page_size=1000))
    assert len(got) == 1440
    assert (got[0]["ts"], got[-1]["ts"]) == ("2001-01-03T00:00:00Z", "2001-01-03T23:59:00Z")
    assert got[100]["volume"] == "100.00000000"


def test_ashare_daily_adjust(ch: Any) -> None:
    tt = sdk()
    raw = list(tt.ashare_daily(D.code, "2001-01-01", "2001-01-30", page_size=7))
    qfq = list(tt.ashare_daily(D.code, "2001-01-01", "2001-01-30", adjust="qfq", page_size=7))
    hfq = list(tt.ashare_daily(D.code, "2001-01-01", "2001-01-30", adjust="hfq"))
    assert len(raw) == len(qfq) == len(hfq) == N_DAYS
    assert raw[0]["close"] == "10.00000000"
    assert (Decimal(qfq[0]["close"]), Decimal(hfq[0]["close"])) == (Decimal(5), Decimal(20))
    assert (qfq[0]["factor"], hfq[0]["factor"]) == ("0.50000000", "2.00000000")
    # 复权表没有的 5 天：复权价为 null，日线本身仍在
    assert [b["close"] for b in qfq[N_ADJ:]] == [None] * (N_DAYS - N_ADJ)
    assert qfq[-1]["raw_close"] == "39.00000000"
    assert qfq[-1]["volume"] == 1029


def test_quality_results_desc_and_filter(ch: Any) -> None:
    tt = sdk()
    lo, hi = "2001-01-03T00:00:00Z", "2001-01-04T00:00:00Z"
    got = list(tt.quality_results(target=D.target, page_size=2, start=lo, end=hi))
    assert [r["run_id"] for r in got] == ["run4", "run3", "run2", "run1", "run0"]
    failed = list(tt.quality_results(target=D.target, passed=False, start=lo, end=hi))
    assert [r["run_id"] for r in failed] == ["run3", "run1"]
    assert tt.requests == 4


def test_reconcile_daily(ch: Any) -> None:
    tt = sdk()
    got = list(tt.reconcile_daily("2001-01-01", "2001-01-10", inst_id=D.inst, page_size=2))
    assert [(r["trade_date"], r["passed"]) for r in got] == [
        ("2001-01-03", True),
        ("2001-01-04", False),
        ("2001-01-05", True),
    ]


def test_catalog_and_cache(ch: Any) -> None:
    conf = ApiConfig(cache_ttl=60)
    c = TestClient(create_app(ClickHouseDB(conf), conf))
    r1, r2 = c.get("/v1/catalog"), c.get("/v1/catalog")
    assert (r1.headers["x-cache"], r2.headers["x-cache"]) == ("MISS", "HIT")
    body = r1.json()
    item = next(x for x in body["crypto"] if x["inst_id"] == D.inst)
    assert item["candles"] == 1500
    assert any(a["code"] == D.code and a["rows"] == N_DAYS for a in body["ashare"])
    assert c.get("/health").json()["clickhouse"]["ok"] is True


def test_readonly_blocks_writes(ch: Any) -> None:
    db = ClickHouseDB(ApiConfig())
    table = f"zz_api_probe_{D.target}"
    with pytest.raises(ApiError) as e:
        db.query(f"CREATE TABLE {table} (a UInt8) ENGINE = Memory", {})
    assert e.value.status == 500
    with pytest.raises(ApiError):
        db.query("INSERT INTO dq_results (run_id) VALUES ('zz-readonly')", {})
    exists = ch.query("EXISTS TABLE {t:Identifier}", parameters={"t": table}).result_rows[0][0]
    rows = ch.query("SELECT count() FROM dq_results WHERE run_id = 'zz-readonly'").result_rows[0][0]
    assert (exists, rows) == (0, 0)


def test_query_timeout_gives_504(ch: Any) -> None:
    db = ClickHouseDB(ApiConfig(query_timeout=1))
    with pytest.raises(ApiError) as e:
        db.query("SELECT sleepEachRow(0.5) FROM numbers(4) SETTINGS max_block_size = 1", {})
    assert (e.value.status, e.value.code) == (504, "db_timeout")
