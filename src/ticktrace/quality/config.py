"""规则配置、被检查的表、检查范围（design §7.1）。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

SEVERITIES = frozenset({"error", "warn"})


@dataclass(frozen=True, slots=True)
class TableSpec:
    """一张被检查的表。

    date_expr：把一行映射到“交易日”的表达式模板，`{p}` 是列名前缀（表别名加点，或空），
    加密货币按 UTC+8 自然日（design §4.1）；
    entity：按交易对或股票代码过滤时用的列；key / key_types：业务唯一键及其 ClickHouse 类型；
    batch_col：批次号列（衍生表没有）；ver_col：ReplacingMergeTree 的版本列（没有时为 None）。
    """

    name: str
    date_expr: str
    entity: str
    key: tuple[str, ...]
    key_types: tuple[str, ...]
    batch_col: str | None
    ver_col: str | None

    def day(self, alias: str = "") -> str:
        return self.date_expr.format(p=f"{alias}." if alias else "")


_UTC8_DAY = "toDate({p}exch_ts, 'Asia/Shanghai')"

TABLES: dict[str, TableSpec] = {
    "trades": TableSpec(
        "trades",
        _UTC8_DAY,
        "inst_id",
        ("exchange", "inst_id", "trade_id"),
        ("String", "String", "UInt64"),
        "batch_id",
        "ver",
    ),
    "book_l1": TableSpec(
        "book_l1",
        _UTC8_DAY,
        "inst_id",
        ("exchange", "inst_id", "seq_id"),
        ("String", "String", "Int64"),
        None,
        None,
    ),
    "ashare_daily": TableSpec(
        "ashare_daily", "{p}trade_date", "code", ("code", "trade_date"), ("String", "Date"), "batch_id", "ver"
    ),
    "ashare_adj_factor": TableSpec(
        "ashare_adj_factor", "{p}ex_date", "code", ("code", "ex_date"), ("String", "Date"), "batch_id", "ver"
    ),
    "ashare_daily_adj": TableSpec(
        "ashare_daily_adj",
        "{p}trade_date",
        "code",
        ("code", "trade_date"),
        ("String", "Date"),
        None,
        "built_at",
    ),
}

# 每种规则必须提供的参数；可选参数在 rules.py 中给默认值
KIND_PARAMS: dict[str, tuple[str, ...]] = {
    "missing_column": ("columns",),
    "null_value": ("columns",),
    "ts_disorder": ("group", "order", "ts"),
    "seq_gap": ("group", "seq"),
    "duplicate_key": (),
    "price_jump": ("group", "order", "price", "threshold"),
    "volume_jump": ("group", "order", "volume", "window", "k"),
    "crossed_book": (),
    "adj_factor_missing": (),
    "adj_mismatch": ("base_table", "pairs", "threshold"),
    "precision_loss": ("base_table", "products"),
}


class ConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Rule:
    name: str
    table: str
    kind: str
    severity: str
    enabled: bool
    params: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Scope:
    """检查范围：交易日区间 [date_from, date_to]，可选只看部分交易对或代码。"""

    date_from: date
    date_to: date
    entities: tuple[str, ...] = ()

    def describe(self) -> str:
        days = self.date_from.isoformat()
        if self.date_to != self.date_from:
            days += f"..{self.date_to.isoformat()}"
        return days + (f" [{','.join(self.entities)}]" if self.entities else "")


def parse_rules(obj: Any) -> list[Rule]:
    if not isinstance(obj, Mapping) or not isinstance(obj.get("rules"), Sequence):
        raise ConfigError("配置文件顶层必须是 {rules: [...]}")
    out: list[Rule] = []
    seen: set[str] = set()
    for i, item in enumerate(obj["rules"]):
        if not isinstance(item, Mapping):
            raise ConfigError(f"第 {i + 1} 条规则不是映射")
        missing = [k for k in ("name", "table", "kind", "severity", "enabled") if k not in item]
        if missing:
            raise ConfigError(f"第 {i + 1} 条规则缺少 {missing}")
        name, table, kind = str(item["name"]), str(item["table"]), str(item["kind"])
        params = item.get("params") or {}
        if name in seen:
            raise ConfigError(f"规则名重复: {name}")
        if kind not in KIND_PARAMS:
            raise ConfigError(f"{name}: 未知的规则种类 {kind}")
        if kind != "missing_column" and table not in TABLES:
            raise ConfigError(f"{name}: 未登记的表 {table}")
        if item["severity"] not in SEVERITIES:
            raise ConfigError(f"{name}: severity 必须是 error 或 warn")
        if not isinstance(item["enabled"], bool):
            raise ConfigError(f"{name}: enabled 必须是布尔值")
        if not isinstance(params, Mapping):
            raise ConfigError(f"{name}: params 必须是映射")
        lacking = [p for p in KIND_PARAMS[kind] if p not in params]
        if lacking:
            raise ConfigError(f"{name}: 缺少参数 {lacking}")
        seen.add(name)
        out.append(Rule(name, table, kind, str(item["severity"]), item["enabled"], dict(params)))
    return out


def load_rules(path: Path) -> list[Rule]:
    return parse_rules(yaml.safe_load(path.read_text(encoding="utf-8")))
