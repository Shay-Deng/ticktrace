"""A 股日线撮合（design §8.3，参考 rqalpha 的 simulation mod 的规则，代码自己实现）。

撮合时点：订单到达后，在该股票下一根日线上按开盘价撮合（``price_field="open"``，默认）；
配置为 ``"close"`` 时，与当日日线同一时刻到达的订单按当日收盘价撮合，否则也等下一根日线。

对每张订单依次检查，每种拒绝或撤单都有原因码（``orders.Reason``）：

1. 停牌（``tradestatus == 0``）或无成交量（``volume == 0``）：撤单 ``NO_VOLUME``。
2. 涨跌停：前收盘 × (1 ± 比例) 四舍五入到分。比例：代码以 300/301/688/689 开头为 20%，其余 ST 为 5%，
   其余为 10%。买单遇到参考价 ≥ 涨停价撤单 ``LIMIT_UP``，卖单遇到参考价 ≤ 跌停价撤单 ``LIMIT_DOWN``。
3. 限价单：买单限价低于参考价、卖单限价高于参考价时当日不成交，按配置撤单（``LIMIT_NOT_REACHED``）或继续保留。
4. 成交价：参考价加比例滑点（买向上取整到分、卖向下取整到分），限制在涨跌停价之内，限价单不劣于限价。
5. 成交量占比上限：成交量 ≤ ``volume_limit × 当日成交量``，向下取整到 100 股，剩余撤单 ``VOLUME_LIMIT``。
6. T+1：卖出量不超过“持仓 − 当日买入”，剩余撤单 ``T1_LOCKED``（持仓本身不足则为 ``INSUFFICIENT_POSITION``）。
7. 资金：买入花费（含费用）不超过可用资金，否则减少到买得起的整手数，剩余撤单 ``INSUFFICIENT_CASH``。
8. 费用：佣金 = max(成交额 × 佣金率, 最低佣金)；卖出另收印花税（2023-08-28 起 0.05%，之前 0.1%）。
   佣金与印花税合计后只向上取整一次（§8.5）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ticktrace.backtest.account import Account
from ticktrace.backtest.events import BarEvent, MarketEvent
from ticktrace.backtest.orders import (
    Fill,
    FillReason,
    Order,
    OrderStatus,
    OrderType,
    OrderUpdate,
    Reason,
)
from ticktrace.backtest.units import BPS_DEN, ceil_div
from ticktrace.core import CASH_SCALE, SCALE, DailyBar, Side, to_scaled

# 0.01 元在 1e-8 定点下的单位
CENT = SCALE // 100
# 1 手 = 100 股（数量为股数 × 1e8）
LOT = 100 * SCALE


@dataclass(frozen=True, slots=True)
class DailyMatcherConfig:
    # "open"：次日开盘价撮合；"close"：当日收盘价撮合
    price_field: str = "open"
    # 成交量占比上限（比例 × 1e8），0 表示不限制
    volume_limit_e8: int = to_scaled("0.25")
    slippage_bps_e8: int = 0
    commission_bps_e8: int = to_scaled("2.5")
    min_commission: int = 5 * CASH_SCALE
    stamp_bps_e8_before: int = to_scaled("10")
    stamp_bps_e8_after: int = to_scaled("5")
    stamp_change_date: str = "2023-08-28"
    # 限价单当日价格不可成交时：True 撤单，False 保留到下一根日线
    cancel_unreached_limit: bool = True

    def __post_init__(self) -> None:
        if self.price_field not in ("open", "close"):
            raise ValueError(f"price_field 只能是 open 或 close: {self.price_field!r}")


def limit_pct(code: str, is_st: bool) -> int:
    """涨跌停比例（百分数）。创业板（300、301）和科创板（688、689）20%；其余 ST 5%；主板 10%。"""
    digits = code.rsplit(".", 1)[-1]
    if digits.startswith(("300", "301", "688", "689")):
        return 20
    return 5 if is_st else 10


def _round_half_up(num: int, den: int) -> int:
    """非负有理数 num/den 四舍五入到整数。"""
    return (2 * num + den) // (2 * den)


def limit_prices(preclose: int, pct: int) -> tuple[int, int]:
    """(跌停价, 涨停价)：前收盘 × (1 ∓ 比例) 四舍五入到分。全程整数运算。"""
    den = 100 * CENT
    up = _round_half_up(preclose * (100 + pct), den) * CENT
    down = _round_half_up(preclose * (100 - pct), den) * CENT
    return down, up


@dataclass(slots=True)
class _State:
    day: str = ""
    # 当日买入量（T+1 不可卖），换日清零
    bought_today: dict[str, int] = field(default_factory=dict)


Notice = Fill | OrderUpdate


class DailyMatcher:
    def __init__(self, account: Account, cfg: DailyMatcherConfig) -> None:
        self.account = account
        self.cfg = cfg
        self.pending: dict[str, list[Order]] = {}
        self.bars: dict[str, DailyBar] = {}
        self.bar_ts: dict[str, int] = {}
        self.out: list[Notice] = []
        self.cancel_ignored = 0
        self._state = _State()
        self._fill_seq = 0
        self._arrive_seq = 0

    def mark_price(self, inst: str) -> int | None:
        bar = self.bars.get(inst)
        return bar.close if bar is not None else None

    def drain(self) -> list[Notice]:
        out, self.out = self.out, []
        return out

    def stamp_rate(self, trade_date: str) -> int:
        # ISO 日期字符串可以直接按字典序比较
        if trade_date >= self.cfg.stamp_change_date:
            return self.cfg.stamp_bps_e8_after
        return self.cfg.stamp_bps_e8_before

    def fee(self, notional: int, side: Side, trade_date: str) -> int:
        """佣金（含最低佣金）+ 卖出印花税，合计后向上取整一次。"""
        commission = max(notional * self.cfg.commission_bps_e8, self.cfg.min_commission * BPS_DEN)
        stamp = notional * self.stamp_rate(trade_date) if side is Side.SELL else 0
        return ceil_div(commission + stamp, BPS_DEN)

    # ---- 行情 ----

    def on_market(self, ev: MarketEvent, now: int) -> None:
        if not isinstance(ev, BarEvent):
            return
        bar = ev.bar
        if bar.trade_date != self._state.day:
            self._state.day = bar.trade_date
            self._state.bought_today.clear()
        self.bars[bar.code] = bar
        self.bar_ts[bar.code] = now
        orders = self.pending.pop(bar.code, [])
        keep = []
        for o in orders:
            self._match(o, bar, now)
            if not o.is_done:
                keep.append(o)
        if keep:
            self.pending[bar.code] = keep

    # ---- 订单 ----

    def on_new(self, o: Order, now: int) -> None:
        reason = self._validate(o)
        o.arrive_ns = now
        if reason is not None:
            self._finish(o, OrderStatus.REJECTED, reason, now)
            return
        o.status = OrderStatus.OPEN
        o.arrive_seq = self._arrive_seq
        self._arrive_seq += 1
        bar = self.bars.get(o.inst)
        if self.cfg.price_field == "close" and bar is not None and self.bar_ts[o.inst] == now:
            self._match(o, bar, now)
            if o.is_done:
                return
        self.pending.setdefault(o.inst, []).append(o)

    def on_cancel(self, o: Order, now: int) -> None:
        orders = self.pending.get(o.inst, [])
        if o not in orders:
            self.cancel_ignored += 1
            return
        orders.remove(o)
        self._finish(o, OrderStatus.CANCELLED, Reason.USER_CANCEL, now)

    def _validate(self, o: Order) -> Reason | None:
        if o.qty <= 0 or o.qty % SCALE:
            return Reason.INVALID_QTY
        if o.side is Side.BUY and o.qty % LOT:
            return Reason.LOT_SIZE
        if o.order_type is OrderType.LIMIT:
            if o.px is None or o.px <= 0:
                return Reason.INVALID_PRICE
            if o.px % CENT:
                return Reason.INVALID_TICK
        return None

    def _match(self, o: Order, bar: DailyBar, now: int) -> None:
        if bar.trade_status == 0 or bar.volume == 0:
            self._finish(o, OrderStatus.CANCELLED, Reason.NO_VOLUME, now)
            return
        close_mode = self.cfg.price_field == "close"
        ref = bar.close if close_mode else bar.open
        down, up = limit_prices(bar.preclose, limit_pct(bar.code, bar.is_st))
        if o.side is Side.BUY and ref >= up:
            self._finish(o, OrderStatus.CANCELLED, Reason.LIMIT_UP, now)
            return
        if o.side is Side.SELL and ref <= down:
            self._finish(o, OrderStatus.CANCELLED, Reason.LIMIT_DOWN, now)
            return
        if o.order_type is OrderType.LIMIT:
            assert o.px is not None
            unreached = o.px < ref if o.side is Side.BUY else o.px > ref
            if unreached:
                if self.cfg.cancel_unreached_limit:
                    self._finish(o, OrderStatus.CANCELLED, Reason.LIMIT_NOT_REACHED, now)
                return
        px = self._deal_price(ref, o, down, up)
        qty = o.remaining
        short: Reason | None = None
        # 成交量占比上限，向下取整到整手
        if self.cfg.volume_limit_e8:
            cap = bar.volume * self.cfg.volume_limit_e8 // SCALE // 100 * LOT
            if qty > cap:
                qty, short = cap, Reason.VOLUME_LIMIT
        if o.side is Side.SELL:
            pos = self.account.position(o.inst)
            sellable = pos - self._state.bought_today.get(o.inst, 0)
            if qty > sellable:
                short = Reason.T1_LOCKED if pos >= qty else Reason.INSUFFICIENT_POSITION
                qty = max(sellable, 0)
        else:
            avail = self.account.available_cash()
            if qty and self._cost(px, qty, o.side, bar.trade_date) > avail:
                lots = min(qty // LOT, avail // (px * LOT))
                while lots > 0 and self._cost(px, lots * LOT, o.side, bar.trade_date) > avail:
                    lots -= 1
                qty, short = lots * LOT, Reason.INSUFFICIENT_CASH
        if qty > 0:
            reason = FillReason.BAR_CLOSE if close_mode else FillReason.BAR_OPEN
            self._fill(o, px, qty, reason, bar.trade_date, now)
        if o.remaining > 0:
            # 走到这里说明上面某个约束限制了数量
            assert short is not None
            self._finish(o, OrderStatus.CANCELLED, short, now)

    def _cost(self, px: int, qty: int, side: Side, trade_date: str) -> int:
        return px * qty + self.fee(px * qty, side, trade_date)

    def _deal_price(self, ref: int, o: Order, down: int, up: int) -> int:
        s = self.cfg.slippage_bps_e8
        if o.side is Side.BUY:
            px = ceil_div(ref * (BPS_DEN + s), BPS_DEN * CENT) * CENT
            px = min(px, up)
            return min(px, o.px) if o.px is not None else px
        px = ref * (BPS_DEN - s) // (BPS_DEN * CENT) * CENT
        px = max(px, down)
        return max(px, o.px) if o.px is not None else px

    def _fill(self, o: Order, px: int, qty: int, reason: FillReason, trade_date: str, now: int) -> None:
        notional = px * qty
        fill = Fill(
            fill_id=self._fill_seq,
            ts_ns=now,
            order_id=o.order_id,
            inst=o.inst,
            side=o.side,
            px=px,
            sz=qty,
            fee=self.fee(notional, o.side, trade_date),
            liquidity="taker",
            reason=reason,
        )
        self._fill_seq += 1
        self.account.apply_fill(fill)
        if o.side is Side.BUY:
            self._state.bought_today[o.inst] = self._state.bought_today.get(o.inst, 0) + qty
        o.filled += qty
        self.out.append(fill)
        if o.remaining == 0:
            o.status = OrderStatus.FILLED
            o.done_ns = now

    def _finish(self, o: Order, status: OrderStatus, reason: Reason, now: int) -> None:
        o.status = status
        o.reason = reason.value
        o.done_ns = now
        self.out.append(OrderUpdate(now, o.order_id, status, reason.value))
