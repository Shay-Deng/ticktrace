"""流式规则与规则引擎的编排（design §7.1）。

数据库用替身：流式查询返回构造的有序行，回表查询按键返回整行 JSON。
检出数精确等于注入数；SQL 规则的语义在 tests/integration 中用真实 ClickHouse 验证。
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from tests.fake_ch import FakeClient
from ticktrace.quality.config import Rule, Scope
from ticktrace.quality.engine import run_rules, select_rules
from ticktrace.quality.rules import KINDS, Context

D = Decimal
DAY = date(2026, 12, 8)
PREV = date(2026, 12, 7)


def _fetch(params: dict[str, Any]) -> list[tuple[Any, ...]]:
    # 回表：每个键返回 (键..., batch_id, row_json)
    return [(*k, "b1", '{"k":1}') for k in params["keys"]]


def client_for(stream_rows: list[tuple[Any, ...]]) -> FakeClient:
    return FakeClient([("AS _d", stream_rows), ("IN {keys:", _fetch)])


def trades(ids: list[int], day: date = DAY, px: str = "100", sz: str = "1") -> list[tuple[Any, ...]]:
    return [(day, "okx", "BTC-USDT", i, "okx", "BTC-USDT", i) for i in ids]


def run(kind: str, table: str, params: dict[str, Any], rows: list[tuple[Any, ...]]) -> Any:
    rule = Rule("r", table, kind, "error", True, params)
    return KINDS[kind](Context(client_for(rows), rule, Scope(DAY, DAY)))


def test_seq_gap_exact() -> None:
    # 删除 3、7、8：2 次断档，缺 3 个编号
    out = run(
        "seq_gap", "trades", {"group": ["exchange", "inst_id"], "seq": "trade_id"}, trades([1, 2, 4, 5, 6, 9])
    )
    assert (out.checked_rows, out.failed_rows, out.detail["missing_ids"]) == (6, 2, 3)
    assert [v.row_key for v in out.violations] == [
        '{"exchange":"okx","inst_id":"BTC-USDT","trade_id":4}',
        '{"exchange":"okx","inst_id":"BTC-USDT","trade_id":9}',
    ]
    assert out.violations[0].batch_id == "b1"
    assert "3..3" in out.violations[0].reason


def test_seq_gap_clean() -> None:
    out = run("seq_gap", "trades", {"group": ["exchange", "inst_id"], "seq": "trade_id"}, trades([1, 2, 3]))
    assert (out.failed_rows, out.violations) == (0, [])


def test_lookback_rows_build_state_but_are_not_counted() -> None:
    # 前一天的 1、2 只用于建立状态：当天从 5 开始，断档 3..4 算在当天
    rows = trades([1, 2], day=PREV) + trades([5, 6])
    params = {"group": ["exchange", "inst_id"], "seq": "trade_id", "lookback_days": 1}
    out = run("seq_gap", "trades", params, rows)
    assert (out.checked_rows, out.failed_rows, out.detail["missing_ids"]) == (2, 1, 2)


def test_ts_disorder_exact() -> None:
    ts = [10, 11, 9, 12, 5, 13]
    rows = [(DAY, "okx", "BTC-USDT", i, "conn-1", t) for i, t in enumerate(ts)]
    out = run("ts_disorder", "trades", {"group": ["conn_id"], "order": ["recv_ts"], "ts": "exch_ts"}, rows)
    assert (out.checked_rows, out.failed_rows) == (6, 2)


def test_price_jump_prev_and_ref_exact() -> None:
    prices = ["100", "101", "120", "119", "100"]
    rows = [(DAY, "okx", "X", i, "okx", "X", D(p)) for i, p in enumerate(prices)]
    params = {"group": ["exchange", "inst_id"], "order": ["trade_id"], "price": "price", "threshold": 0.05}
    # 注入一个尖峰 120：上冲和回落各 1 次（101→120、119→100）
    assert run("price_jump", "trades", params, rows).failed_rows == 2
    daily = [
        (DAY, "sh.600000", DAY, "sh.600000", D("11.20"), D("10.00")),
        (DAY, "sh.600001", DAY, "sh.600001", D("10.90"), D("10.00")),
    ]
    p2 = {"group": ["code"], "order": ["trade_date"], "price": "close", "ref": "preclose", "threshold": 0.11}
    assert run("price_jump", "ashare_daily", p2, daily).failed_rows == 1


def test_volume_jump_exact() -> None:
    vols = ["1", "1", "1", "1", "50", "1"]
    rows = [(DAY, "okx", "X", i, "okx", "X", D(v)) for i, v in enumerate(vols)]
    params = {"group": ["exchange", "inst_id"], "order": ["trade_id"], "volume": "size", "window": 3, "k": 10}
    assert run("volume_jump", "trades", params, rows).failed_rows == 1


def test_quarantine_capped_but_count_exact() -> None:
    rule = Rule(
        "r", "trades", "seq_gap", "error", True, {"group": ["exchange", "inst_id"], "seq": "trade_id"}
    )
    ctx = Context(client_for(trades([1, 3, 5, 7])), rule, Scope(DAY, DAY), max_quarantine=1)
    out = KINDS["seq_gap"](ctx)
    assert (out.failed_rows, len(out.violations)) == (3, 1)


def test_engine_writes_one_result_per_rule_and_quarantine() -> None:
    client = client_for(trades([1, 2, 4]))
    rules = [
        Rule(
            "gap", "trades", "seq_gap", "error", True, {"group": ["exchange", "inst_id"], "seq": "trade_id"}
        ),
        Rule(
            "off", "trades", "seq_gap", "warn", False, {"group": ["exchange", "inst_id"], "seq": "trade_id"}
        ),
    ]
    report = run_rules(client, rules, Scope(DAY, DAY), run_id="dq-test")
    assert [r.rule for r in report.results] == ["gap"]
    assert report.failed_rules == ["gap"]
    (res,) = client.inserts["dq_results"]
    assert res[0] == "dq-test"
    assert res[6:9] == (3, 1, 0)
    assert '"missing_ids": 1' in res[10]
    assert len(client.inserts["dq_quarantine"]) == report.quarantined == 1


def test_select_rules() -> None:
    rules = [
        Rule("a", "trades", "duplicate_key", "warn", False),
        Rule("b", "trades", "duplicate_key", "warn", True),
    ]
    assert [r.name for r in select_rules(rules, None)] == ["b"]
    assert [r.name for r in select_rules(rules, ["a"])] == ["a"]
    with pytest.raises(KeyError):
        select_rules(rules, ["zzz"])
