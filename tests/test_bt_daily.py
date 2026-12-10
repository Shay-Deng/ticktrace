"""A 股日线撮合规则（design §8.3）。价格为 1e-8 定点，数量为股数 × 1e8。"""

from __future__ import annotations

import pytest

from tests.backtest_helpers import bar, order, trade
from ticktrace.backtest.account import Account
from ticktrace.backtest.daily import CENT, LOT, DailyMatcher, DailyMatcherConfig, limit_pct, limit_prices
from ticktrace.backtest.events import BarEvent, TradeEvent
from ticktrace.backtest.orders import Fill, FillReason, Order, OrderStatus, OrderUpdate, Reason
from ticktrace.core import CASH_SCALE, SCALE, DailyBar, Side, to_scaled

BUY, SELL = Side.BUY, Side.SELL
CODE = "sh.600000"


def yuan(text: str) -> int:
    return to_scaled(text)


def shares(n: int) -> int:
    return n * SCALE


@pytest.mark.parametrize(
    ("preclose", "pct", "down", "up"),
    [
        ("10.00", 10, "9.00", "11.00"),
        # 7.23 × 1.1 = 7.953 → 7.95；7.23 × 0.9 = 6.507 → 6.51
        ("7.23", 10, "6.51", "7.95"),
        # 正好在 0.005 上：2.15 × 1.1 = 2.365 → 2.37；2.15 × 0.9 = 1.935 → 1.94（四舍五入）
        ("2.15", 10, "1.94", "2.37"),
        # ST 5%：3.65 × 1.05 = 3.8325 → 3.83；3.65 × 0.95 = 3.4675 → 3.47
        ("3.65", 5, "3.47", "3.83"),
        ("265.09", 20, "212.07", "318.11"),
    ],
)
def test_limit_prices(preclose: str, pct: int, down: str, up: str) -> None:
    assert limit_prices(yuan(preclose), pct) == (yuan(down), yuan(up))


@pytest.mark.parametrize(
    ("code", "is_st", "pct"),
    [
        ("sh.600000", False, 10),
        ("sz.000001", True, 5),
        ("sz.300750", False, 20),
        ("sz.301001", True, 20),
        ("sh.688981", False, 20),
        ("sh.689009", False, 20),
    ],
)
def test_limit_pct(code: str, is_st: bool, pct: int) -> None:
    assert limit_pct(code, is_st) == pct


class Sim:
    def __init__(self, cash: str = "1000000", cfg: DailyMatcherConfig | None = None) -> None:
        self.account = Account.open(yuan(cash) * SCALE)
        self.m = DailyMatcher(self.account, cfg or DailyMatcherConfig(min_commission=0, commission_bps_e8=0))
        self.ts = 0

    def bar(self, b: DailyBar) -> None:
        self.ts += 1
        self.m.on_market(BarEvent(self.ts, b), self.ts)

    def new(self, o: Order) -> Order:
        self.m.on_new(o, self.ts)
        return o

    def notices(self) -> list[Fill | OrderUpdate]:
        return self.m.drain()


def test_next_open_fill() -> None:
    s = Sim()
    s.bar(bar(CODE, "2024-01-02", yuan("10.00")))
    o = s.new(order(1, BUY, shares(1000), None, inst=CODE))
    assert s.notices() == []
    assert o.status.value == "open"
    s.bar(bar(CODE, "2024-01-03", yuan("10.10"), close=yuan("10.50")))
    [f] = s.notices()
    assert isinstance(f, Fill)
    assert (f.px, f.sz, f.reason, f.liquidity) == (yuan("10.10"), shares(1000), FillReason.BAR_OPEN, "taker")
    assert o.status is OrderStatus.FILLED
    assert s.account.position(CODE) == shares(1000)
    assert s.m.mark_price(CODE) == yuan("10.50")
    assert s.m.mark_price("x") is None


def test_close_mode_same_bar_and_waits_otherwise() -> None:
    s = Sim(cfg=DailyMatcherConfig(price_field="close", commission_bps_e8=0, min_commission=0))
    s.bar(bar(CODE, "2024-01-02", yuan("10.00"), close=yuan("10.20")))
    s.new(order(1, BUY, shares(100), None, inst=CODE))
    [f] = s.notices()
    assert isinstance(f, Fill)
    assert (f.px, f.reason) == (yuan("10.20"), FillReason.BAR_CLOSE)
    # 晚于当日日线到达的订单等下一根日线的收盘价
    s.ts += 1
    o2 = s.new(order(2, BUY, shares(100), None, inst=CODE))
    assert s.notices() == []
    assert o2.status is OrderStatus.OPEN
    s.bar(bar(CODE, "2024-01-03", yuan("10.00"), close=yuan("10.30")))
    [f2] = s.notices()
    assert isinstance(f2, Fill)
    assert f2.px == yuan("10.30")


def test_price_field_validated() -> None:
    with pytest.raises(ValueError, match="price_field"):
        DailyMatcherConfig(price_field="vwap")


@pytest.mark.parametrize(("status", "volume"), [(0, 0), (1, 0), (0, 1000)])
def test_no_volume_cancels(status: int, volume: int) -> None:
    s = Sim()
    s.new(order(1, BUY, shares(100), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00"), status=status, volume=volume))
    assert s.notices() == [OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.NO_VOLUME.value)]


def test_limit_up_blocks_buy_limit_down_blocks_sell() -> None:
    s = Sim()
    s.account.positions[CODE] = shares(1000)
    s.new(order(1, BUY, shares(100), None, inst=CODE))
    s.new(order(2, SELL, shares(100), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("11.00"), preclose=yuan("10.00")))
    n = s.notices()
    assert n[0] == OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.LIMIT_UP.value)
    assert isinstance(n[1], Fill)
    assert n[1].side is SELL
    s.new(order(3, SELL, shares(100), None, inst=CODE))
    s.new(order(4, BUY, shares(100), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-04", yuan("9.90"), preclose=yuan("11.00")))
    n = s.notices()
    assert n[0] == OrderUpdate(2, 3, OrderStatus.CANCELLED, Reason.LIMIT_DOWN.value)
    assert isinstance(n[1], Fill)
    assert n[1].side is BUY


def test_st_limit_uses_five_percent() -> None:
    s = Sim()
    s.new(order(1, BUY, shares(100), None, inst=CODE))
    # ST：前收 2.00，涨停 2.10
    s.bar(bar(CODE, "2024-01-03", yuan("2.10"), preclose=yuan("2.00"), is_st=True))
    assert s.notices() == [OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.LIMIT_UP.value)]


def test_volume_limit_rounds_down_to_lot() -> None:
    s = Sim()
    o = s.new(order(1, BUY, shares(500), None, inst=CODE))
    # 1000 股 × 25% = 250 → 向下取整到 200 股
    s.bar(bar(CODE, "2024-01-03", yuan("10.00"), volume=1000))
    n = s.notices()
    assert isinstance(n[0], Fill)
    assert n[0].sz == shares(200)
    assert n[1] == OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.VOLUME_LIMIT.value)
    assert o.filled == shares(200)
    # 上限为 0 时整单撤销
    s.new(order(2, BUY, shares(100), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-04", yuan("10.00"), volume=399))
    assert s.notices() == [OrderUpdate(2, 2, OrderStatus.CANCELLED, Reason.VOLUME_LIMIT.value)]


def test_volume_limit_disabled() -> None:
    s = Sim(cfg=DailyMatcherConfig(volume_limit_e8=0, commission_bps_e8=0, min_commission=0))
    s.new(order(1, BUY, shares(500), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00"), volume=100))
    [f] = s.notices()
    assert isinstance(f, Fill)
    assert f.sz == shares(500)


def test_t_plus_one() -> None:
    s = Sim(cfg=DailyMatcherConfig(price_field="close", commission_bps_e8=0, min_commission=0))
    s.bar(bar(CODE, "2024-01-02", yuan("10.00")))
    s.new(order(1, BUY, shares(300), None, inst=CODE))
    s.new(order(2, SELL, shares(300), None, inst=CODE))
    n = s.notices()
    assert isinstance(n[0], Fill)
    assert n[1] == OrderUpdate(1, 2, OrderStatus.CANCELLED, Reason.T1_LOCKED.value)
    s.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    s.new(order(3, SELL, shares(300), None, inst=CODE))
    [f] = s.notices()
    assert isinstance(f, Fill)
    assert f.sz == shares(300)
    assert s.account.position(CODE) == 0


def test_sell_without_position_and_odd_lot_close() -> None:
    s = Sim()
    s.new(order(1, SELL, shares(100), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    assert s.notices() == [OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.INSUFFICIENT_POSITION.value)]
    # 零股可以一次性卖出
    s.account.positions[CODE] = shares(150)
    s.new(order(2, SELL, shares(150), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-04", yuan("10.00")))
    [f] = s.notices()
    assert isinstance(f, Fill)
    assert f.sz == shares(150)


def test_partial_position_sell() -> None:
    s = Sim()
    s.account.positions[CODE] = shares(100)
    o = s.new(order(1, SELL, shares(300), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    n = s.notices()
    assert isinstance(n[0], Fill)
    assert n[0].sz == shares(100)
    assert n[1] == OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.INSUFFICIENT_POSITION.value)
    assert o.filled == shares(100)


def test_insufficient_cash_reduces_to_affordable_lots() -> None:
    cfg = DailyMatcherConfig()
    s = Sim(cash="5000", cfg=cfg)
    s.new(order(1, BUY, shares(1000), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    n = s.notices()
    # 400 股 = 4000 元 + 5 元最低佣金；500 股 = 5005 元 > 5000
    assert isinstance(n[0], Fill)
    assert n[0].sz == shares(400)
    assert n[1] == OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.INSUFFICIENT_CASH.value)
    assert s.account.cash == yuan("995") * SCALE
    s.new(order(2, BUY, shares(100), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-04", yuan("10.00")))
    assert s.notices() == [OrderUpdate(2, 2, OrderStatus.CANCELLED, Reason.INSUFFICIENT_CASH.value)]


def test_fees_commission_min_and_stamp_dates() -> None:
    m = DailyMatcher(Account.open(0), DailyMatcherConfig())
    notional_10k = yuan("10000") * SCALE
    # 买入 1 万元：佣金 2.5 元，不足 5 元按 5 元；买入无印花税
    assert m.fee(notional_10k, BUY, "2024-01-02") == 5 * CASH_SCALE
    notional_100k = yuan("100000") * SCALE
    # 卖出 10 万元：佣金 25 元 + 印花税 0.1%（100 元）或 0.05%（50 元）
    assert m.fee(notional_100k, SELL, "2023-08-25") == 125 * CASH_SCALE
    assert m.fee(notional_100k, SELL, "2023-08-28") == 75 * CASH_SCALE


def test_fee_rounded_once() -> None:
    m = DailyMatcher(Account.open(0), DailyMatcherConfig(min_commission=0))
    # 3 个最小单位：佣金 7.5e-4、印花税 1.5e-3（单位），分别取整是 1 + 1，合计后取整是 1
    assert m.fee(3, SELL, "2024-01-02") == 1
    assert m.fee(0, BUY, "2024-01-02") == 0


def test_slippage_and_clamps() -> None:
    cfg = DailyMatcherConfig(slippage_bps_e8=to_scaled("10"), commission_bps_e8=0, min_commission=0)
    s = Sim(cfg=cfg)
    s.account.positions[CODE] = shares(1000)
    s.new(order(1, BUY, shares(100), None, inst=CODE))
    s.new(order(2, SELL, shares(100), None, inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    n = [x for x in s.notices() if isinstance(x, Fill)]
    # 10.00 × 1.001 = 10.01；10.00 × 0.999 = 9.99
    assert [f.px for f in n] == [yuan("10.01"), yuan("9.99")]
    cfg2 = DailyMatcherConfig(slippage_bps_e8=to_scaled("100"), commission_bps_e8=0, min_commission=0)
    s2 = Sim(cfg=cfg2)
    s2.account.positions[CODE] = shares(1000)
    s2.new(order(1, BUY, shares(100), None, inst=CODE))
    s2.bar(bar(CODE, "2024-01-03", yuan("10.99"), preclose=yuan("10.00")))
    s2.new(order(2, SELL, shares(100), None, inst=CODE))
    s2.bar(bar(CODE, "2024-01-04", yuan("9.91"), preclose=yuan("11.00")))
    # 10.99 × 1.01 = 11.0999 → 11.10，超过涨停 11.00；9.91 × 0.99 = 9.8109 → 9.81，低于跌停 9.90
    assert [f.px for f in s2.notices() if isinstance(f, Fill)] == [yuan("11.00"), yuan("9.90")]


def test_limit_order_unreached_cancel_or_keep() -> None:
    s = Sim()
    s.new(order(1, BUY, shares(100), yuan("9.90"), inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    assert s.notices() == [OrderUpdate(1, 1, OrderStatus.CANCELLED, Reason.LIMIT_NOT_REACHED.value)]
    keep = Sim(cfg=DailyMatcherConfig(cancel_unreached_limit=False, commission_bps_e8=0, min_commission=0))
    keep.account.positions[CODE] = shares(100)
    o = keep.new(order(1, SELL, shares(100), yuan("10.10"), inst=CODE))
    keep.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    assert keep.notices() == []
    assert o.status is OrderStatus.OPEN
    keep.bar(bar(CODE, "2024-01-04", yuan("10.20")))
    [f] = keep.notices()
    assert isinstance(f, Fill)
    assert f.px == yuan("10.20")


def test_limit_price_caps_slipped_price() -> None:
    cfg = DailyMatcherConfig(slippage_bps_e8=to_scaled("100"), commission_bps_e8=0, min_commission=0)
    s = Sim(cfg=cfg)
    s.account.positions[CODE] = shares(100)
    s.new(order(1, BUY, shares(100), yuan("10.05"), inst=CODE))
    s.new(order(2, SELL, shares(100), yuan("9.95"), inst=CODE))
    s.bar(bar(CODE, "2024-01-03", yuan("10.00")))
    assert [f.px for f in s.notices() if isinstance(f, Fill)] == [yuan("10.05"), yuan("9.95")]


@pytest.mark.parametrize(
    ("o", "reason"),
    [
        (order(1, BUY, 0, None, inst=CODE), Reason.INVALID_QTY),
        (order(1, BUY, SCALE // 2, None, inst=CODE), Reason.INVALID_QTY),
        (order(1, BUY, shares(150), None, inst=CODE), Reason.LOT_SIZE),
        (order(1, BUY, shares(100), 0, inst=CODE), Reason.INVALID_PRICE),
        (order(1, BUY, shares(100), CENT // 2, inst=CODE), Reason.INVALID_TICK),
    ],
)
def test_rejects(o: Order, reason: Reason) -> None:
    s = Sim()
    s.new(o)
    assert s.notices() == [OrderUpdate(0, 1, OrderStatus.REJECTED, reason.value)]


def test_cancel_pending_and_ignore_unknown() -> None:
    s = Sim()
    o = s.new(order(1, BUY, LOT, None, inst=CODE))
    s.m.on_cancel(o, 0)
    assert s.notices() == [OrderUpdate(0, 1, OrderStatus.CANCELLED, Reason.USER_CANCEL.value)]
    s.m.on_cancel(o, 0)
    assert s.m.cancel_ignored == 1
    # 非日线行情对 A 股撮合无影响
    s.m.on_market(TradeEvent(1, trade(1, 1, BUY)), 1)
    assert s.notices() == []
