"""A 股端到端：原始层 → 入库 → 复权 → 全部 A 股规则（design §6.5、§7.1、§7.2）。

数据：tests/fixtures/baostock_601012_2021q2.jsonl，是 2026-12-10 实测拉取的原始层记录原样摘出的一段
（sh.601012 2021-05-06..2021-07-30 的三种复权日线，以及该代码的全部复权因子，
含 2021-06-23 每 10 股转增 4 股）。
每次测试把代码替换成随机的新代码，避免与库中真实数据和上次运行混在一起。

先跑一遍干净数据，断言全部规则不合格数为 0；再注入问题，断言每条规则的检出数精确等于注入后可推出的数目。
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from ticktrace.ashare.adjust import run_adjust
from ticktrace.ashare.ingest import GROUP_FACTOR, GROUP_K, load_segment
from ticktrace.ashare.rawlog import RawRecord, SegmentWriter, decode_record
from ticktrace.quality.config import Scope, load_rules
from ticktrace.quality.engine import run_rules
from ticktrace.store.clickhouse import connect, migrate

pytestmark = pytest.mark.integration

FIXTURE = Path(__file__).parent.parent / "fixtures" / "baostock_601012_2021q2.jsonl"
D0, D1 = date(2021, 5, 6), date(2021, 7, 30)
EX_DATE = "2021-06-23"
ASHARE_TABLES = {"ashare_daily", "ashare_adj_factor", "ashare_daily_adj"}

Mutator = Callable[[RawRecord, dict[str, Any]], dict[str, Any] | None]


@pytest.fixture(scope="module")
def client() -> Any:
    migrate()
    return connect()


@pytest.fixture
def merges_stopped(client: Any) -> Iterator[None]:
    client.command("SYSTEM STOP MERGES ashare_daily")
    yield
    client.command("SYSTEM START MERGES ashare_daily")


def records() -> list[RawRecord]:
    return [decode_record(line) for line in FIXTURE.read_bytes().splitlines(keepends=True)]


def load(client: Any, root: Path, code: str, mutate: Mutator | None = None) -> dict[str, Any]:
    """把夹具写成两个新的原始段（代码替换为 code，可修改或删除记录），再按正式流程入库。"""
    start = time.time_ns()
    writers = {
        GROUP_FACTOR: SegmentWriter(root, GROUP_FACTOR, start),
        GROUP_K: SegmentWriter(root, GROUP_K, start),
    }
    for rec in records():
        assert rec.query is not None
        obj = json.loads(rec.text)
        obj["code"] = code
        if mutate is not None:
            changed = mutate(rec, obj)
            if changed is None:
                continue
            obj = changed
        group = GROUP_FACTOR if rec.query["api"] == "query_adjust_factor" else GROUP_K
        query = {**rec.query, "code": code}
        writers[group].append(
            RawRecord(rec.recv_ns, rec.conn_id, json.dumps(obj, separators=(",", ":")), query)
        )
    out: dict[str, Any] = {}
    for group, target in ((GROUP_FACTOR, "ashare_adj_factor"), (GROUP_K, "ashare_daily")):
        seg = writers[group].seal()
        assert seg is not None
        out[target] = load_segment(client, root, seg.raw_file, target, datetime.now(UTC))
    out["adjust"] = run_adjust(client, [code])
    return out


def run_ashare_rules(client: Any, code: str) -> dict[str, tuple[int, int, int]]:
    rules = [r for r in load_rules(Path("config/quality.yaml")) if r.table in ASHARE_TABLES]
    rep = run_rules(client, rules, Scope(D0, D1, (code,)))
    rows = client.query(
        "SELECT r.rule, r.checked_rows, r.failed_rows, countIf(q.rule != '') FROM dq_results AS r "
        "LEFT JOIN (SELECT rule FROM dq_quarantine WHERE run_id = {id:String}) AS q ON r.rule = q.rule "
        "WHERE r.run_id = {id:String} GROUP BY r.rule, r.checked_rows, r.failed_rows",
        parameters={"id": rep.run_id},
    ).result_rows
    return {str(r[0]): (int(r[1]), int(r[2]), int(r[3])) for r in rows}


def code_() -> str:
    return f"zz.{uuid.uuid4().hex[:10]}"


def test_clean_fixture_passes_every_rule(client: Any, tmp_path: Path) -> None:
    code = code_()
    out = load(client, tmp_path, code)
    assert (out["ashare_daily"].inserted, out["ashare_daily"].quarantined) == (61, 0)
    adj = out["adjust"]
    assert (adj.rows, adj.mismatch_qfq, adj.mismatch_hfq, adj.factor_missing, adj.rounded) == (61, 0, 0, 0, 0)
    res = run_ashare_rules(client, code)
    assert len(res) == 11
    assert {k: v[1] for k, v in res.items() if v[1]} == {}
    assert res["ashare_daily_price_jump"][0] == 61


def test_injected_problems_detected_exactly(client: Any, tmp_path: Path, merges_stopped: None) -> None:
    code = code_()
    last = "2021-07-30"
    null_day = "2021-05-20"

    def mutate(rec: RawRecord, obj: dict[str, Any]) -> dict[str, Any] | None:
        assert rec.query is not None
        flag = rec.query.get("adjustflag")
        # ① 缺失因子：删除 2021-06-23（转增）的因子记录
        if obj.get("dividOperateDate") == EX_DATE:
            return None
        # ② 入库阶段空值：第一天的不复权收盘价为空（该行进隔离表、不进标准层；它是首行，不影响后续比较）
        if flag == "3" and obj.get("date") == "2021-05-06":
            obj["close"] = ""
        # ③ 标准层空值：一天的厂商前复权价为空（入库为 NULL）
        if flag == "2" and obj.get("date") == null_day:
            obj["close"] = ""
        # ④ 价格跳变：最后一天的不复权收盘价改为前收盘价 × 1.15（最后一天，不影响下一天的比较）
        if flag == "3" and obj.get("date") == last:
            obj["close"] = str((Decimal(obj["preclose"]) * Decimal("1.15")).quantize(Decimal("0.0001")))
        return obj

    out = load(client, tmp_path, code, mutate)
    assert (out["ashare_daily"].inserted, out["ashare_daily"].quarantined) == (60, 1)
    q = client.query(
        "SELECT rule, count() FROM dq_quarantine "
        "WHERE rule LIKE 'ingest.%' AND row_key LIKE {k:String} GROUP BY rule",
        parameters={"k": f"%{code}%"},
    ).result_rows
    assert q == [("ingest.null_value", 1)]

    # ⑤ 物理重复：把 2 行原样再写一次
    cols = [r[0] for r in client.query("DESCRIBE TABLE ashare_daily").result_rows]
    dup = client.query(
        "SELECT * FROM ashare_daily FINAL "
        "WHERE code = {c:String} AND trade_date IN ('2021-06-01', '2021-06-02')",
        parameters={"c": code},
    ).result_rows
    client.insert("ashare_daily", [list(r) for r in dup], column_names=cols)

    # 2021-06-23 起 28 个交易日都退回旧因子，复权价与厂商不一致；最后一天的收盘价被改，本来就不一致
    after_ex = 28
    res = run_ashare_rules(client, code)
    expected_failed = {
        "ashare_daily_missing_column": 0,
        "ashare_daily_null_value": 1,
        "ashare_daily_duplicate_key": 2,
        "ashare_daily_price_jump": 1,
        "ashare_daily_volume_jump": 0,
        "ashare_daily_adj_factor_missing": 1,
        "ashare_adj_factor_duplicate_key": 0,
        "ashare_daily_adj_missing_column": 0,
        "ashare_daily_adj_mismatch": after_ex,
        "ashare_daily_adj_precision_loss": 0,
        # 前复权价在除权日（因子缺失导致的断崖）和最后一天（注入的跳变）各跳变一次
        "ashare_daily_adj_price_jump": 2,
    }
    assert {k: res[k][1] for k in expected_failed} == expected_failed
    # 隔离表行数与不合格数一致（missing_column 规则没有违规行）
    assert all(res[k][2] == res[k][1] for k in expected_failed)
    adj = out["adjust"]
    # 程序内交叉验证：前复权少比较 1 行（厂商价为空）
    assert (adj.compared_qfq, adj.compared_hfq) == (59, 60)
    assert (adj.mismatch_qfq, adj.mismatch_hfq) == (after_ex, after_ex)
