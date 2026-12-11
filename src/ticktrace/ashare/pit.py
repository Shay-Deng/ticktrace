"""时点正确的查询：某一天在市的股票、某一天的指数成分、交易日（design §6.7）。

所有查询只用"查询时点之前已经生效、并且已经知道"的信息：
- 主表取 `known_from <= known_at` 的最新一版属性（双时态中的记录时间）；
- 在市条件用有效时间：`ipo_date <= D` 且 `out_date` 为空或 `out_date > D`；
- 指数名单取 `update_date <= D` 的最新一版。
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

# 股票在 baostock 中的类型代号（1 股票、2 指数、3 其他、4 可转债、5 ETF）
STOCK_TYPE = 1
# 未指定 known_at 时用一个足够远的未来时刻，表示"用目前知道的全部信息"
FAR_FUTURE = datetime(2200, 1, 1, tzinfo=UTC)


def latest_master_sql() -> str:
    """主表在 known_at 时刻的最新一版，参数 {known_at:DateTime64(3)}。

    用 argMax(tuple(...)) 一次取整行：ClickHouse 聚合函数跳过 NULL，逐列 argMax 会把新版本中为空的
    out_date 错当成旧版本的值。
    """
    return (
        "SELECT code, tupleElement(v, 1) AS code_name, tupleElement(v, 2) AS sec_type, "
        "tupleElement(v, 3) AS ipo_date, tupleElement(v, 4) AS out_date, tupleElement(v, 5) AS status "
        "FROM (SELECT code, argMax(tuple(code_name, sec_type, ipo_date, out_date, status), known_from) AS v "
        "FROM security_master_hist FINAL WHERE known_from <= {known_at:DateTime64(3)} GROUP BY code)"
    )


def is_listed(ipo_date: date | None, out_date: date | None, as_of: date) -> bool:
    """D 日是否在市：已上市且尚未退市（退市日当天不再在市）。与 listed_universe 的 SQL 条件一致。"""
    if ipo_date is None or ipo_date > as_of:
        return False
    return out_date is None or out_date > as_of


def listed_universe(client: Any, as_of: date, known_at: datetime | None = None) -> list[str]:
    """as_of 当天在市的全部股票代码（含后来退市的），按代码排序。"""
    rows = client.query(
        f"SELECT code FROM ({latest_master_sql()}) WHERE sec_type = {STOCK_TYPE} "
        "AND ipo_date <= {d:Date} AND (out_date IS NULL OR out_date > {d:Date}) ORDER BY code",
        parameters={"d": as_of, "known_at": known_at or FAR_FUTURE},
    ).result_rows
    return [str(r[0]) for r in rows]


def index_members_asof(client: Any, index: str, as_of: date) -> tuple[date | None, list[str]]:
    """as_of 当天有效的指数名单：update_date <= as_of 的最新一版。没有任何一版时返回 (None, [])。"""
    (version,) = client.query(
        "SELECT max(update_date) FROM index_members FINAL "
        "WHERE index_code = {i:String} AND update_date <= {d:Date}",
        parameters={"i": index, "d": as_of},
    ).result_rows[0]
    # max() 在没有行时返回 1970-01-01
    if version is None or version <= date(1970, 1, 1):
        return None, []
    rows = client.query(
        "SELECT code FROM index_members FINAL WHERE index_code = {i:String} AND update_date = {v:Date} "
        "ORDER BY code",
        parameters={"i": index, "v": version},
    ).result_rows
    return version, [str(r[0]) for r in rows]


def index_codes_since(client: Any, index: str, since: date) -> list[str]:
    """since 当天有效的那一版及之后各版名单中出现过的全部代码（含后来被调出的）。"""
    base, _ = index_members_asof(client, index, since)
    rows = client.query(
        "SELECT DISTINCT code FROM index_members FINAL "
        "WHERE index_code = {i:String} AND update_date >= {b:Date} ORDER BY code",
        parameters={"i": index, "b": base or since},
    ).result_rows
    return [str(r[0]) for r in rows]


def trading_days(client: Any, start: date, end: date) -> list[date]:
    rows = client.query(
        "SELECT calendar_date FROM trade_calendar FINAL WHERE is_trading_day = 1 "
        "AND calendar_date BETWEEN {s:Date} AND {e:Date} ORDER BY calendar_date",
        parameters={"s": start, "e": end},
    ).result_rows
    return [r[0] for r in rows]
