"""规则配置解析与校验（design §7.1）。"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ticktrace.quality.config import KIND_PARAMS, TABLES, ConfigError, Scope, load_rules, parse_rules
from ticktrace.quality.rules import KINDS


def test_repo_config_is_valid_and_covers_every_kind() -> None:
    rules = load_rules(Path("config/quality.yaml"))
    assert {r.kind for r in rules} == set(KIND_PARAMS) == set(KINDS)
    assert {r.table for r in rules} >= {"trades", "book_l1", "ashare_daily", "ashare_daily_adj"}
    assert all(r.severity in {"error", "warn"} for r in rules)


def _one(**over: Any) -> dict[str, Any]:
    rule: dict[str, Any] = {
        "name": "r",
        "table": "trades",
        "kind": "duplicate_key",
        "severity": "warn",
        "enabled": True,
    }
    rule.update(over)
    return {"rules": [rule]}


@pytest.mark.parametrize(
    ("obj", "msg"),
    [
        ([], "顶层"),
        ({"rules": ["x"]}, "不是映射"),
        ({"rules": [{"name": "r"}]}, "缺少"),
        (_one(kind="nope"), "未知的规则种类"),
        (_one(table="nope"), "未登记的表"),
        (_one(severity="fatal"), "severity"),
        (_one(enabled="yes"), "布尔"),
        (_one(params=[1]), "映射"),
        (_one(kind="seq_gap", params={"group": ["inst_id"]}), "缺少参数"),
        ({"rules": [_one()["rules"][0], _one()["rules"][0]]}, "重复"),
    ],
)
def test_invalid_configs_rejected(obj: Any, msg: str) -> None:
    with pytest.raises(ConfigError, match=msg):
        parse_rules(obj)


def test_missing_column_may_target_any_table() -> None:
    rules = parse_rules(_one(kind="missing_column", table="whatever", params={"columns": ["a"]}))
    assert rules[0].params["columns"] == ["a"]


def test_scope_and_table_spec() -> None:
    assert Scope(date(2026, 12, 8), date(2026, 12, 8)).describe() == "2026-12-08"
    assert Scope(date(2020, 1, 1), date(2020, 1, 3), ("a", "b")).describe() == "2020-01-01..2020-01-03 [a,b]"
    assert TABLES["trades"].day("t") == "toDate(t.exch_ts, 'Asia/Shanghai')"
    assert TABLES["ashare_daily"].day() == "trade_date"
