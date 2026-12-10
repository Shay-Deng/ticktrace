"""账户：现金、持仓、冻结与守恒（design §8.4）。

- 现金 ``cash``：1e-16 报价货币；持仓 ``positions[inst]``：1e-8 标的。全部是 Python 整数，没有溢出、没有舍入。
- 每笔成交：``cash -= side × px × sz + fee``，``pos += side × sz``。
- 冻结：挂单期间按“剩余量在限价上的最坏花费”冻结现金或持仓，下单前检查“可用 = 余额 − 冻结”。
  冻结只影响下单检查，不改变余额，所以不参与守恒等式。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ticktrace.backtest.orders import Fill


@dataclass(slots=True)
class _Reservation:
    cash: int
    inst: str
    qty: int


@dataclass(slots=True)
class Account:
    cash: int
    positions: dict[str, int] = field(default_factory=dict)
    # 以下为累计量，用于守恒校验和报告
    fees: int = 0
    # Σ(side × px × sz)：净买入花费（买为正）
    net_spent: int = 0
    # Σ(side × sz)，按标的
    net_qty: dict[str, int] = field(default_factory=dict)
    initial_cash: int = 0
    initial_positions: dict[str, int] = field(default_factory=dict)
    _reservations: dict[int, _Reservation] = field(default_factory=dict)
    _reserved_cash: int = 0
    _reserved_qty: dict[str, int] = field(default_factory=dict)

    @classmethod
    def open(cls, cash: int, positions: dict[str, int] | None = None) -> Account:
        pos = dict(positions or {})
        return cls(cash=cash, positions=dict(pos), initial_cash=cash, initial_positions=dict(pos))

    def position(self, inst: str) -> int:
        return self.positions.get(inst, 0)

    # ---- 冻结 ----

    def available_cash(self) -> int:
        return self.cash - self._reserved_cash

    def available_qty(self, inst: str) -> int:
        return self.position(inst) - self._reserved_qty.get(inst, 0)

    def reserve(self, order_id: int, cash: int, inst: str, qty: int) -> None:
        """设置（或替换）某张订单的冻结额。"""
        self.release(order_id)
        self._reservations[order_id] = _Reservation(cash, inst, qty)
        self._reserved_cash += cash
        if qty:
            self._reserved_qty[inst] = self._reserved_qty.get(inst, 0) + qty

    def release(self, order_id: int) -> None:
        r = self._reservations.pop(order_id, None)
        if r is None:
            return
        self._reserved_cash -= r.cash
        if r.qty:
            self._reserved_qty[r.inst] -= r.qty

    # ---- 成交 ----

    def apply_fill(self, fill: Fill) -> None:
        signed = int(fill.side) * fill.px * fill.sz
        self.cash -= signed + fill.fee
        self.positions[fill.inst] = self.position(fill.inst) + int(fill.side) * fill.sz
        self.fees += fill.fee
        self.net_spent += signed
        self.net_qty[fill.inst] = self.net_qty.get(fill.inst, 0) + int(fill.side) * fill.sz

    def conserved(self) -> bool:
        """守恒等式（design §8.4）：cash_0 − Σfee = cash_t + Σ(side × px × sz)，持仓同理，整数精确相等。"""
        if self.initial_cash - self.fees != self.cash + self.net_spent:
            return False
        insts = set(self.positions) | set(self.initial_positions)
        return all(
            self.position(i) == self.initial_positions.get(i, 0) + self.net_qty.get(i, 0) for i in insts
        )

    def equity(self, marks: dict[str, int]) -> tuple[int, int]:
        """按标记价格计算 (持仓市值, 总权益)，单位 1e-16。没有标记价的标的按 0 计。"""
        value = sum(qty * marks.get(inst, 0) for inst, qty in self.positions.items())
        return value, self.cash + value
