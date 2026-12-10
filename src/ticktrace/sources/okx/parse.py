"""OKX 报文解析：WebSocket 推送、REST 响应、归档 CSV 行 → core 中的数据类型（design §2.1、§2.2）。

解析函数都是纯函数，输入原始文本和来源信息，输出标准化对象，方便从原始层逐字节重放（G4）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ticktrace.core import (
    BookAction,
    BookMsg,
    Level,
    Lineage,
    Side,
    Source,
    Trade,
    from_scaled,
    to_scaled,
    to_scaled_lenient,
)

EXCHANGE = "okx"
BOOK_CHANNELS = frozenset({"books", "books5"})


@dataclass(frozen=True, slots=True)
class Control:
    """非行情的控制报文：订阅确认、错误、通知、pong。"""

    kind: str
    payload: dict[str, Any]


def parse_ws(text: str, recv_ns: int, lineage: Lineage) -> list[Trade] | BookMsg | Control:
    """解析一条 WebSocket 文本报文。"""
    if text == "pong":
        return Control("pong", {})
    obj = json.loads(text)
    if "event" in obj:
        return Control(str(obj["event"]), obj)
    channel = obj["arg"]["channel"]
    if channel == "trades-all":
        return [_trade(d, recv_ns, lineage) for d in obj["data"]]
    if channel in BOOK_CHANNELS:
        # books5 每条都是全量快照，没有 action 字段
        action = BookAction(obj.get("action", "snapshot"))
        return _book(obj["arg"]["instId"], channel, action, obj["data"][0], recv_ns, lineage)
    return Control("unknown_channel", obj)


def _trade(d: dict[str, Any], recv_ns: int, lineage: Lineage) -> Trade:
    return Trade(
        exchange=EXCHANGE,
        inst_id=str(d["instId"]),
        trade_id=int(d["tradeId"]),
        px=to_scaled(d["px"]),
        sz=to_scaled(d["sz"]),
        side=Side.parse(d["side"]),
        exch_ts_ms=int(d["ts"]),
        recv_ns=recv_ns,
        lineage=lineage,
    )


def _levels(rows: list[list[str]]) -> tuple[Level, ...]:
    # OKX 价位格式：[价格, 数量, 已废弃字段(恒为 "0"), 订单数]
    return tuple(Level(to_scaled(r[0]), to_scaled(r[1]), int(r[3])) for r in rows)


def _book(
    inst_id: str, channel: str, action: BookAction, d: dict[str, Any], recv_ns: int, lineage: Lineage
) -> BookMsg:
    return BookMsg(
        exchange=EXCHANGE,
        inst_id=inst_id,
        channel=channel,
        action=action,
        seq_id=int(d["seqId"]),
        prev_seq_id=int(d.get("prevSeqId", -1)),
        exch_ts_ms=int(d["ts"]),
        recv_ns=recv_ns,
        bids=_levels(d["bids"]),
        asks=_levels(d["asks"]),
        lineage=lineage,
    )


def parse_rest_trades(text: str, recv_ns: int, lineage: Lineage) -> list[Trade]:
    """解析 /api/v5/market/history-trades 响应。"""
    obj = json.loads(text)
    if obj.get("code") != "0":
        raise ValueError(f"REST 返回错误: {obj.get('code')} {obj.get('msg')}")
    return [_trade(d, recv_ns, lineage) for d in obj["data"]]


def parse_rest_book(text: str, inst_id: str, recv_ns: int, lineage: Lineage) -> BookMsg:
    """解析 /api/v5/market/books 响应，作为全量快照返回（用于 REST 参照比对）。"""
    obj = json.loads(text)
    if obj.get("code") != "0":
        raise ValueError(f"REST 返回错误: {obj.get('code')} {obj.get('msg')}")
    return _book(inst_id, "rest_books", BookAction.SNAPSHOT, obj["data"][0], recv_ns, lineage)


ARCHIVE_HEADER = ("instrument_name", "trade_id", "side", "price", "size", "created_time", "source")


def parse_archive_row(row: list[str], recv_ns: int, lineage: Lineage) -> tuple[Trade, list[str]]:
    """解析归档 CSV 的一行（表头见 ARCHIVE_HEADER）。recv_ns 用归档下载时间。

    返回 (成交, 规范化说明)。归档中存在浮点序列化误差（如数量 ``0.0021595299999999998``），
    这类值舍入到 8 位小数后入库，并在说明里记录原值，由调用方写入隔离表（design §2.2、§7.1）。
    """
    notes = []
    px, px_fixed = to_scaled_lenient(row[3])
    sz, sz_fixed = to_scaled_lenient(row[4])
    if px_fixed:
        notes.append(f"price {row[3]} -> {from_scaled(px)}")
    if sz_fixed:
        notes.append(f"size {row[4]} -> {from_scaled(sz)}")
    trade = Trade(
        exchange=EXCHANGE,
        inst_id=row[0],
        trade_id=int(row[1]),
        px=px,
        sz=sz,
        side=Side.parse(row[2]),
        exch_ts_ms=int(row[5]),
        recv_ns=recv_ns,
        lineage=lineage,
    )
    return trade, notes


def archive_lineage(raw_file: str, offset: int, batch_id: str, conn_id: str) -> Lineage:
    return Lineage(Source.ARCHIVE, conn_id, raw_file, offset, batch_id)
