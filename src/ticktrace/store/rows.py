"""core 类型 → ClickHouse 行（design §5.2、§4.3）。列顺序与表结构一一对应。"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

from ticktrace.core import BookMsg, Trade, from_scaled, row_version

TRADE_COLUMNS = (
    "exchange",
    "inst_id",
    "trade_id",
    "price",
    "size",
    "side",
    "exch_ts",
    "recv_ts",
    "source",
    "batch_id",
    "conn_id",
    "raw_file",
    "raw_offset",
    "ver",
)

BOOK_COLUMNS = (
    "exchange",
    "inst_id",
    "channel",
    "action",
    "seq_id",
    "prev_seq_id",
    "side",
    "price",
    "size",
    "orders",
    "exch_ts",
    "recv_ts",
    "source",
    "batch_id",
    "conn_id",
    "raw_file",
    "raw_offset",
    "ver",
)


def ms_to_dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, UTC)


def ns_to_dt(ns: int) -> datetime:
    # 先拆成整秒和微秒，避免大整数转浮点丢失微秒精度
    sec, rem = divmod(ns, 1_000_000_000)
    return datetime.fromtimestamp(sec, UTC).replace(microsecond=rem // 1000)


def trade_row(t: Trade, batch_id: str) -> list[Any]:
    lin = t.lineage
    return [
        t.exchange,
        t.inst_id,
        t.trade_id,
        from_scaled(t.px),
        from_scaled(t.sz),
        t.side.label,
        ms_to_dt(t.exch_ts_ms),
        ns_to_dt(t.recv_ns),
        lin.source.value,
        batch_id or lin.batch_id,
        lin.conn_id,
        lin.raw_file,
        lin.raw_offset,
        row_version(lin.source, t.recv_ns),
    ]


def book_rows(m: BookMsg, batch_id: str) -> list[list[Any]]:
    """一条订单簿推送展开成每个价位一行。"""
    lin = m.lineage
    common_tail = [
        ms_to_dt(m.exch_ts_ms),
        ns_to_dt(m.recv_ns),
        lin.source.value,
        batch_id or lin.batch_id,
        lin.conn_id,
        lin.raw_file,
        lin.raw_offset,
        row_version(lin.source, m.recv_ns),
    ]
    rows = []
    for side, levels in (("bid", m.bids), ("ask", m.asks)):
        for lv in levels:
            rows.append(
                [
                    m.exchange,
                    m.inst_id,
                    m.channel,
                    m.action.value,
                    m.seq_id,
                    m.prev_seq_id,
                    side,
                    from_scaled(lv.px),
                    from_scaled(lv.sz),
                    lv.orders,
                    *common_tail,
                ]
            )
    return rows


def columns(rows: Sequence[Sequence[Any]], width: int) -> list[list[Any]]:
    """行转列（clickhouse-connect 的 column_oriented 插入更快）。"""
    cols: list[list[Any]] = [[] for _ in range(width)]
    for r in rows:
        for i, v in enumerate(r):
            cols[i].append(v)
    return cols


def trade_rows(trades: Iterable[Trade], batch_id: str) -> list[list[Any]]:
    return [trade_row(t, batch_id) for t in trades]
