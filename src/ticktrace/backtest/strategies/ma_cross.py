"""A 股双均线示例（只用于演示日线撮合规则，不做策略研究）。

每只股票：快线（``fast`` 日收盘均价）上穿慢线且没有持仓时，按 ``value`` 元折算整手数下市价买单；
下穿且有持仓时市价卖出全部持仓。停牌日不参与均线计算。均线比较用整数交叉相乘，不做除法。
订单在下一根日线按开盘价撮合（由 DailyMatcher 配置决定）。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

from ticktrace.backtest.strategy import BaseStrategy, Context
from ticktrace.backtest.units import parse_decimal
from ticktrace.core import SCALE, DailyBar, Side


@dataclass(frozen=True, slots=True)
class MaCrossParams:
    fast: int
    slow: int
    # 每次建仓的目标金额（1e-8 定点，元）
    value: int

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MaCrossParams:
        p = cls(fast=int(d["fast"]), slow=int(d["slow"]), value=parse_decimal(d["value"], "value"))
        if not 0 < p.fast < p.slow:
            raise ValueError("要求 0 < fast < slow")
        return p


@dataclass(slots=True)
class _Code:
    closes: deque[int] = field(default_factory=deque)
    # 上一次快线减慢线的符号：1、0、-1；None 表示均线还没形成
    last_sign: int | None = None


class MaCross(BaseStrategy):
    def __init__(self, params: MaCrossParams) -> None:
        self.p = params
        self.codes: dict[str, _Code] = {}

    def on_bar(self, ctx: Context, bar: DailyBar) -> None:
        if bar.trade_status == 0 or bar.volume == 0:
            return
        st = self.codes.setdefault(bar.code, _Code())
        st.closes.append(bar.close)
        if len(st.closes) > self.p.slow:
            st.closes.popleft()
        if len(st.closes) < self.p.slow:
            return
        closes = list(st.closes)
        fast_sum = sum(closes[-self.p.fast :])
        slow_sum = sum(closes)
        # fast_sum / fast 与 slow_sum / slow 比较，交叉相乘避免除法
        diff = fast_sum * self.p.slow - slow_sum * self.p.fast
        sign = (diff > 0) - (diff < 0)
        prev, st.last_sign = st.last_sign, sign
        if prev is None or ctx.open_orders(bar.code):
            return
        pos = ctx.position(bar.code)
        if prev <= 0 < sign and pos == 0:
            # 整手数 = floor(目标金额 / (收盘价 × 100 股))
            lots = self.p.value // (bar.close * 100)
            if lots > 0:
                ctx.submit(bar.code, Side.BUY, lots * 100 * SCALE, tag="golden")
        elif prev >= 0 > sign and pos > 0:
            ctx.submit(bar.code, Side.SELL, pos, tag="death")


def build(params: dict[str, Any]) -> MaCross:
    return MaCross(MaCrossParams.from_dict(params))
