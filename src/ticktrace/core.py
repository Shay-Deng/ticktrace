"""跨模块共享的数据契约（design §4）。

所有模块之间只通过这里定义的类型交换数据。价格与数量一律是按 SCALE 放大的整数，
避免浮点误差，也让回测结果可以逐位复现（design §4.2、§8.4）。
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

# 价格、数量的定点放大倍数：1 单位 = 1e-8
SCALE = 10**8
# 现金单位：价格整数 × 数量整数，正好是 1e-16 报价货币
CASH_SCALE = SCALE * SCALE
# ClickHouse 中价格、数量列的小数位数，与 SCALE 对应
DECIMALS = 8


class PrecisionError(ValueError):
    """数值的小数位超过 DECIMALS，按质量问题处理，不做舍入（design §4.2）。"""


def to_scaled(text: str | Decimal) -> int:
    """把交易所给出的十进制字符串精确转换成定点整数。

    支持科学计数法（OKX 归档里出现过 ``1.1e-05``）。超过 8 位小数时抛 PrecisionError。
    """
    try:
        value = text if isinstance(text, Decimal) else Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"不是合法数字: {text!r}") from exc
    if not value.is_finite():
        raise ValueError(f"不是有限数: {text!r}")
    scaled = value.scaleb(DECIMALS)
    integral = scaled.to_integral_value()
    if scaled != integral:
        raise PrecisionError(f"小数位超过 {DECIMALS} 位: {text!r}")
    return int(integral)


# 浮点序列化误差的判定阈值：舍入前后的相对差不超过 1e-12（float64 约有 15～17 位有效数字）
FLOAT_ARTIFACT_REL_TOL = Decimal("1e-12")


def to_scaled_lenient(text: str) -> tuple[int, bool]:
    """与 to_scaled 相同，但能识别浮点序列化误差（如 ``0.0021595299999999998``）。

    小数位超过 8 位、且舍入到 8 位后相对差不超过 FLOAT_ARTIFACT_REL_TOL 时，返回舍入值和 True；
    差得更多则仍抛 PrecisionError。只用于已知存在这类误差的数据源（OKX 归档，design §2.2）。
    """
    try:
        return to_scaled(text), False
    except PrecisionError:
        value = Decimal(text)
        rounded = value.quantize(Decimal(1).scaleb(-DECIMALS), rounding=ROUND_HALF_EVEN)
        if value != 0 and abs(rounded - value) <= abs(value) * FLOAT_ARTIFACT_REL_TOL:
            return to_scaled(rounded), True
        raise


def from_scaled(value: int) -> Decimal:
    """定点整数还原为 Decimal（写入 ClickHouse Decimal(18, 8) 列时使用）。"""
    return Decimal(value).scaleb(-DECIMALS)


class Side(enum.IntEnum):
    """成交方向或订单方向。数值用于现金/持仓的符号运算：买 +1，卖 -1。"""

    BUY = 1
    SELL = -1

    @classmethod
    def parse(cls, text: str) -> Side:
        if text == "buy":
            return cls.BUY
        if text == "sell":
            return cls.SELL
        raise ValueError(f"未知方向: {text!r}")

    @property
    def label(self) -> str:
        return "buy" if self is Side.BUY else "sell"


class Source(enum.StrEnum):
    """数据来源（design §4.3）。"""

    WS = "ws"
    REST = "rest"
    ARCHIVE = "archive"
    BAOSTOCK = "baostock"


# 同一条业务数据有多份来源时，ReplacingMergeTree 保留 rank 最大者（design §5.4）
SOURCE_RANK: dict[Source, int] = {Source.WS: 3, Source.REST: 2, Source.ARCHIVE: 1, Source.BAOSTOCK: 1}
_VER_BASE = 10**15


def row_version(source: Source, recv_ns: int) -> int:
    """确定性的版本号：优先实时来源，同来源优先最早收到的那份。"""
    recv_ms = recv_ns // 1_000_000
    if not 0 <= recv_ms < _VER_BASE:
        raise ValueError(f"recv_ns 超出范围: {recv_ns}")
    return SOURCE_RANK[source] * _VER_BASE + (_VER_BASE - 1 - recv_ms)


@dataclass(frozen=True, slots=True)
class Lineage:
    """每一行数据的来源信息（design §4.3）。"""

    source: Source
    conn_id: str
    raw_file: str
    raw_offset: int
    batch_id: str = ""


@dataclass(frozen=True, slots=True)
class Trade:
    """一笔逐笔成交。exch_ts_ms 为交易所毫秒时间，recv_ns 为本机收到时间。"""

    exchange: str
    inst_id: str
    trade_id: int
    px: int
    sz: int
    side: Side
    exch_ts_ms: int
    recv_ns: int
    lineage: Lineage


class BookAction(enum.StrEnum):
    SNAPSHOT = "snapshot"
    UPDATE = "update"


@dataclass(frozen=True, slots=True)
class Level:
    """一个价位：价格、数量（0 表示删除该价位）、订单数。"""

    px: int
    sz: int
    orders: int = 0


@dataclass(frozen=True, slots=True)
class BookMsg:
    """一条订单簿推送（books 频道的快照或增量，或 books5 全量快照）。"""

    exchange: str
    inst_id: str
    channel: str
    action: BookAction
    seq_id: int
    prev_seq_id: int
    exch_ts_ms: int
    recv_ns: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    lineage: Lineage


@dataclass(frozen=True, slots=True)
class DailyBar:
    """A 股不复权日线（design §2.3）。volume 单位为股，amount 为元（定点整数）。"""

    code: str
    trade_date: str
    open: int
    high: int
    low: int
    close: int
    preclose: int
    volume: int
    amount: int
    trade_status: int
    is_st: bool
    lineage: Lineage = field(compare=False)
