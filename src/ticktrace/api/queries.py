"""各端点的 SQL 与行格式（design §13.1、§13.2）。

SQL 文本里只有固定的列名和 `{name:Type}` 服务端参数，请求内容一律作为参数传入。
价格、数量以字符串输出（Decimal 原样，不经过浮点），时间是带 Z 的 UTC ISO 字符串。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from ticktrace.api.cursor import decode_cursor, encode_cursor
from ticktrace.api.db import Database
from ticktrace.ashare import pit

Fmt = Callable[[Any], Any]


def dec(v: Any) -> str | None:
    return None if v is None else format(v, "f")


def ts_s(v: datetime) -> str:
    return v.strftime("%Y-%m-%dT%H:%M:%SZ")


def ts_ms(v: datetime) -> str:
    return v.strftime("%Y-%m-%dT%H:%M:%S.") + f"{v.microsecond // 1000:03d}Z"


def ts_us(v: datetime) -> str:
    return v.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def day(v: date) -> str:
    return v.isoformat()


def same(v: Any) -> Any:
    return v


def key_text(v: Any) -> str:
    """排序键写进游标的文本，能被 ClickHouse 按对应类型解析。"""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S.%f")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return format(v, "f")
    return str(v)


@dataclass(frozen=True, slots=True)
class Col:
    name: str
    fmt: Fmt = same
    # 空时就是列名本身
    expr: str = ""

    def select(self) -> str:
        return f"{self.expr} AS {self.name}" if self.expr else self.name


@dataclass(frozen=True, slots=True)
class Key:
    # 输出列名（游标从这一列取值）、参数类型、比较时用的 SQL 表达式
    name: str
    ch_type: str
    expr: str


@dataclass(frozen=True, slots=True)
class ListSpec:
    endpoint: str
    cols: tuple[Col, ...]
    # FROM 之后的部分，含一个 {where} 占位，由过滤条件和游标条件填充
    source: str
    keys: tuple[Key, ...]
    desc: bool = False
    settings: Mapping[str, Any] = field(default_factory=dict)


def run_list(
    db: Database,
    spec: ListSpec,
    conds: list[str],
    params: dict[str, Any],
    limit: int,
    cursor: str | None,
) -> dict[str, Any]:
    """键集分页：取 limit + 1 行，多出的一行说明还有下一页。"""
    conds = list(conds)
    params = dict(params)
    if cursor:
        vals = decode_cursor(cursor, spec.endpoint, len(spec.keys))
        lhs = ", ".join(k.expr for k in spec.keys)
        rhs = ", ".join(f"{{c{i}:{k.ch_type}}}" for i, k in enumerate(spec.keys))
        conds.append(f"({lhs}) {'<' if spec.desc else '>'} ({rhs})")
        params.update({f"c{i}": v for i, v in enumerate(vals)})
    where = " AND ".join(conds) if conds else "1"
    order = ", ".join(f"{k.name} {'DESC' if spec.desc else 'ASC'}" for k in spec.keys)
    select = ", ".join(c.select() for c in spec.cols)
    sql = (
        f"SELECT {select} FROM {spec.source.replace('{where}', where)} "
        f"ORDER BY {order} LIMIT {{limit:UInt32}}"
    )
    params["limit"] = limit + 1
    rows = db.query(sql, params, spec.settings)
    more = len(rows) > limit
    rows = rows[:limit]
    names = [c.name for c in spec.cols]
    next_cursor = None
    if more:
        last = rows[-1]
        next_cursor = encode_cursor(spec.endpoint, [key_text(last[names.index(k.name)]) for k in spec.keys])
    data = [
        {c.name: (None if v is None else c.fmt(v)) for c, v in zip(spec.cols, r, strict=True)} for r in rows
    ]
    return {"data": data, "count": len(data), "next_cursor": next_cursor}


TS_KEY = "DateTime64(6, 'UTC')"

CANDLES = ListSpec(
    endpoint="candles",
    cols=(
        Col("ts", ts_s),
        Col("open", dec),
        Col("high", dec),
        Col("low", dec),
        Col("close", dec),
        Col("volume", dec),
        Col("trades"),
        Col("first_id"),
        Col("last_id"),
    ),
    source="candles_1m FINAL WHERE {where}",
    keys=(Key("ts", TS_KEY, "ts"),),
)

_TRADE_COLS = (
    Col("trade_id"),
    Col("exch_ts", ts_ms),
    Col("price", dec),
    Col("size", dec),
    Col("side", str),
    Col("recv_ts", ts_us),
    Col("source", str),
)
_LINEAGE_COLS = (Col("batch_id"), Col("raw_file"), Col("raw_offset"), Col("ver"))


def trades_spec(lineage: bool) -> ListSpec:
    return ListSpec(
        endpoint="trades",
        cols=_TRADE_COLS + (_LINEAGE_COLS if lineage else ()),
        source="trades FINAL WHERE {where}",
        keys=(Key("trade_id", "UInt64", "trade_id"),),
    )


_ASHARE_TAIL = (Col("volume"), Col("amount", dec), Col("trade_status"), Col("is_st"))

ASHARE_RAW = ListSpec(
    endpoint="ashare_daily",
    cols=(
        Col("trade_date", day),
        Col("open", dec),
        Col("high", dec),
        Col("low", dec),
        Col("close", dec),
        Col("preclose", dec),
        *_ASHARE_TAIL,
    ),
    source="ashare_daily FINAL WHERE {where}",
    keys=(Key("trade_date", "Date", "trade_date"),),
)


def ashare_adj_spec(adjust: str) -> ListSpec:
    """前复权或后复权：日线左连复权表，复权表里还没有的日期复权价为 null。"""
    p = adjust
    factor = "fore_factor" if adjust == "qfq" else "back_factor"
    return ListSpec(
        endpoint="ashare_daily",
        cols=(
            Col("trade_date", day, "d.trade_date"),
            Col("open", dec, f"a.{p}_open"),
            Col("high", dec, f"a.{p}_high"),
            Col("low", dec, f"a.{p}_low"),
            Col("close", dec, f"a.{p}_close"),
            Col("factor", dec, f"a.{factor}"),
            Col("raw_close", dec, "d.close"),
            Col("volume", same, "d.volume"),
            Col("amount", dec, "d.amount"),
            Col("trade_status", same, "d.trade_status"),
            Col("is_st", same, "d.is_st"),
        ),
        source=(
            "(SELECT trade_date, close, volume, amount, trade_status, is_st FROM ashare_daily FINAL "
            "WHERE {where}) AS d "
            f"LEFT JOIN (SELECT trade_date, {factor}, {p}_open, {p}_high, {p}_low, {p}_close "
            "FROM ashare_daily_adj FINAL WHERE code = {code:String} "
            "AND trade_date BETWEEN {start:Date} AND {end:Date}) AS a ON d.trade_date = a.trade_date"
        ),
        keys=(Key("trade_date", "Date", "trade_date"),),
        settings={"join_use_nulls": 1},
    )


QUALITY_RESULTS = ListSpec(
    endpoint="quality_results",
    cols=(
        Col("started_at", ts_ms),
        Col("run_id"),
        Col("rule"),
        Col("kind"),
        Col("severity"),
        Col("target"),
        Col("scope"),
        Col("checked_rows"),
        Col("failed_rows"),
        Col("passed", bool),
        Col("duration_ms"),
        Col("detail"),
    ),
    source="dq_results WHERE {where}",
    keys=(
        Key("started_at", TS_KEY, "started_at"),
        Key("run_id", "String", "run_id"),
        Key("rule", "String", "rule"),
    ),
    desc=True,
)

RECONCILE = ListSpec(
    endpoint="reconcile_daily",
    cols=(
        Col("trade_date", day),
        Col("exchange"),
        Col("inst_id"),
        Col("archive_count"),
        Col("db_count"),
        Col("ws_count"),
        Col("live_count"),
        Col("archive_volume", dec),
        Col("db_volume", dec),
        Col("archive_first"),
        Col("archive_last"),
        Col("db_first"),
        Col("db_last"),
        Col("missing"),
        Col("extra"),
        Col("mismatched"),
        Col("missing_ranges"),
        Col("ws_completeness"),
        Col("live_completeness"),
        Col("completeness"),
        Col("passed", bool),
        Col("checked_at", ts_ms),
    ),
    source="reconcile_daily FINAL WHERE {where}",
    keys=(
        Key("trade_date", "Date", "trade_date"),
        Key("exchange", "String", "exchange"),
        Key("inst_id", "String", "inst_id"),
    ),
)

CATALOG_CANDLES = (
    "SELECT exchange, inst_id, min(ts), max(ts), count() FROM candles_1m FINAL "
    "GROUP BY exchange, inst_id ORDER BY exchange, inst_id"
)
# 成交只取首末时间：min/max 不受未合并的重复行影响，不需要 FINAL
CATALOG_TRADES = (
    "SELECT exchange, inst_id, min(exch_ts), max(exch_ts) FROM trades "
    "GROUP BY exchange, inst_id ORDER BY exchange, inst_id"
)
CATALOG_ASHARE = (
    "SELECT code, min(trade_date), max(trade_date), count() FROM ashare_daily FINAL "
    "GROUP BY code ORDER BY code"
)


def catalog(db: Database) -> dict[str, Any]:
    crypto: dict[tuple[str, str], dict[str, Any]] = {}
    for ex, inst, first, last in db.query(CATALOG_TRADES, {}):
        crypto[(ex, inst)] = {"exchange": ex, "inst_id": inst, "trades_first": ts_ms(first)}
        crypto[(ex, inst)]["trades_last"] = ts_ms(last)
    for ex, inst, first, last, n in db.query(CATALOG_CANDLES, {}):
        item = crypto.setdefault((ex, inst), {"exchange": ex, "inst_id": inst})
        item.update({"candles_first": ts_s(first), "candles_last": ts_s(last), "candles": n})
    ashare = [
        {"code": code, "first": day(first), "last": day(last), "rows": n}
        for code, first, last, n in db.query(CATALOG_ASHARE, {})
    ]
    return {"crypto": [crypto[k] for k in sorted(crypto)], "ashare": ashare}


class PitAdapter:
    """把 Database 包成 pit.py 使用的 clickhouse_connect 接口（`query(sql, parameters=).result_rows`）。

    股票池和指数名单的时点规则只在 pit.py 实现一次（design §6.7、§14.1），查询服务原样复用。
    """

    def __init__(self, db: Database) -> None:
        self.db = db

    def query(self, sql: str, parameters: Mapping[str, Any]) -> SimpleNamespace:
        return SimpleNamespace(result_rows=self.db.query(sql, parameters))


def universe(db: Database, as_of: date, known_at: datetime | None) -> dict[str, Any]:
    """as_of 当天在市的全部股票（design §6.7 `listed_universe`）。"""
    codes = pit.listed_universe(PitAdapter(db), as_of, known_at)
    return {
        "date": day(as_of),
        "known_at": None if known_at is None else ts_ms(known_at),
        "count": len(codes),
        "codes": codes,
    }


def index_members(db: Database, index: str, as_of: date) -> dict[str, Any]:
    """as_of 当天有效的指数名单（design §6.7 `index_members_asof`）。"""
    version, codes = pit.index_members_asof(PitAdapter(db), index, as_of)
    return {
        "index": index,
        "date": day(as_of),
        "version": None if version is None else day(version),
        "count": len(codes),
        "codes": codes,
    }
