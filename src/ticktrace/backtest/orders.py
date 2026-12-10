"""订单、成交与原因码（design §8.2、§8.3）。

每一种成交、拒绝、撤单都有原因码，写进 ``fills.csv`` 和 ``orders.csv``，可以逐笔追溯。
"""

from __future__ import annotations

import enum
from dataclasses import dataclass

from ticktrace.core import Side


class OrderType(enum.StrEnum):
    LIMIT = "limit"
    # 市价单只用于 A 股日线（按开盘价或收盘价撮合）；加密货币一律用限价单
    MARKET = "market"


class TimeInForce(enum.StrEnum):
    # 一直有效，直到成交或撤单
    GTC = "gtc"
    # 立即成交，剩余部分撤单
    IOC = "ioc"


class OrderStatus(enum.StrEnum):
    # 已提交，还没有到达撮合（处于订单延迟中）
    PENDING = "pending"
    # 已到达撮合并挂单（或 A 股等待下一根日线）
    OPEN = "open"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


TERMINAL = frozenset({OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED})


class FillReason(enum.StrEnum):
    """成交原因。"""

    # 加密货币：主动成交，逐档吃对手盘（§8.2）
    TAKER = "TAKER"
    # 加密货币：出现成交价严格优于我方限价的逐笔成交，剩余全部以限价成交（§8.2）
    CROSSED = "CROSSED"
    # 加密货币：成交价等于限价，排队量被消耗完后溢出部分成交（§8.2）
    QUEUE = "QUEUE"
    # 加密货币：对手方最优价穿过或触及我方挂单价（盘口已不可能保留我方挂单），剩余全部以限价成交
    BOOK_CROSS = "BOOK_CROSS"
    # A 股：按日线开盘价撮合（§8.3）
    BAR_OPEN = "BAR_OPEN"
    # A 股：按日线收盘价撮合（§8.3，可配置）
    BAR_CLOSE = "BAR_CLOSE"


class Reason(enum.StrEnum):
    """订单被拒绝或撤销的原因。"""

    # 策略主动撤单
    USER_CANCEL = "USER_CANCEL"
    # IOC 订单主动成交后的剩余部分
    IOC_REMAINDER = "IOC_REMAINDER"
    # 委托数量或价格不合法
    INVALID_QTY = "INVALID_QTY"
    INVALID_PRICE = "INVALID_PRICE"
    # 价格不是最小变动价位的整数倍
    INVALID_TICK = "INVALID_TICK"
    # 低于最小下单量
    BELOW_MIN_SIZE = "BELOW_MIN_SIZE"
    # A 股买入数量不是 100 股的整数倍
    LOT_SIZE = "LOT_SIZE"
    UNKNOWN_INST = "UNKNOWN_INST"
    # 加密货币：订单簿尚未同步（没有快照或 seqId 断链）
    BOOK_NOT_SYNCED = "BOOK_NOT_SYNCED"
    # 可用资金不足（含冻结）
    INSUFFICIENT_CASH = "INSUFFICIENT_CASH"
    # 可用持仓不足（含冻结）
    INSUFFICIENT_POSITION = "INSUFFICIENT_POSITION"
    # A 股 T+1：持仓够，但其中有当日买入、不能卖出的部分
    T1_LOCKED = "T1_LOCKED"
    # A 股：买单遇到涨停价、卖单遇到跌停价
    LIMIT_UP = "LIMIT_UP"
    LIMIT_DOWN = "LIMIT_DOWN"
    # A 股：停牌或无成交量
    NO_VOLUME = "NO_VOLUME"
    # A 股：超过成交量占比上限的剩余部分
    VOLUME_LIMIT = "VOLUME_LIMIT"
    # A 股：限价单当日价格不可成交，且配置为撤单
    LIMIT_NOT_REACHED = "LIMIT_NOT_REACHED"
    # 市价单只支持 A 股
    MARKET_NOT_SUPPORTED = "MARKET_NOT_SUPPORTED"


@dataclass(slots=True)
class Order:
    """一张订单。数量为 1e-8 定点整数（A 股为股数 × 1e8），价格为 1e-8 定点整数。"""

    order_id: int
    inst: str
    side: Side
    qty: int
    px: int | None
    order_type: OrderType
    tif: TimeInForce
    # 策略提交时的事件时间
    submit_ns: int
    status: OrderStatus = OrderStatus.PENDING
    filled: int = 0
    # 到达撮合的事件时间
    arrive_ns: int = -1
    # 到达撮合的先后序号（时间优先用它，而不是 order_id）
    arrive_seq: int = -1
    # 加密货币挂单：排在我方前面的量（§8.2）
    queue_ahead: int = 0
    reason: str = ""
    done_ns: int = -1
    # 策略自定义标签，原样写入 orders.csv，便于审计
    tag: str = ""

    @property
    def remaining(self) -> int:
        return self.qty - self.filled

    @property
    def is_done(self) -> bool:
        return self.status in TERMINAL


@dataclass(frozen=True, slots=True)
class Fill:
    """一笔成交。fee 为现金单位（1e-16），liquidity 为 maker / taker。"""

    fill_id: int
    ts_ns: int
    order_id: int
    inst: str
    side: Side
    px: int
    sz: int
    fee: int
    liquidity: str
    reason: FillReason

    @property
    def notional(self) -> int:
        return self.px * self.sz


@dataclass(frozen=True, slots=True)
class OrderUpdate:
    """订单进入终态（撤单或拒绝）的回报。成交回报用 Fill。"""

    ts_ns: int
    order_id: int
    status: OrderStatus
    reason: str
