"""回测里的整数单位与精确格式化（design §4.2、§8.5）。

- 价格、数量：``core.SCALE``（1e-8）定点整数；
- 现金、手续费：``core.CASH_SCALE``（1e-16）定点整数，等于价格整数 × 数量整数；
- 费率、比例：以 1e-8 为单位的整数（``rate_e8``），例如 2.5 个基点写作 ``to_scaled("2.5")``，
  比例 25% 写作 ``to_scaled("0.25")``。

全程不使用浮点数；唯一的取整发生在手续费（向上取整一次）和 A 股价格（到分）。
"""

from __future__ import annotations

from decimal import Decimal

from ticktrace.core import CASH_SCALE, SCALE, to_scaled

# 1 个基点 = 1e-4；费率以“基点 × 1e8”的整数保存，换算成比例要再除以 1e4 × 1e8
BPS_DEN = 10_000 * SCALE


def ceil_div(a: int, b: int) -> int:
    """整数向上取整除法，b 必须为正。对负数也正确（向正无穷取整）。"""
    if b <= 0:
        raise ValueError("除数必须为正")
    return -(-a // b)


def parse_decimal(value: object, what: str) -> int:
    """把配置里的数（字符串、整数，或 YAML 解析出的浮点数）精确转成 1e-8 定点整数。

    浮点数先取 ``repr`` 再按十进制解析，例如 YAML 里的 ``2.5`` 得到精确的 2.5。
    """
    if isinstance(value, bool):
        raise ValueError(f"{what} 不能是布尔值")
    if isinstance(value, int):
        return value * SCALE
    if isinstance(value, float):
        return to_scaled(Decimal(repr(value)))
    if isinstance(value, str):
        return to_scaled(value)
    raise ValueError(f"{what} 必须是数字或数字字符串，得到 {value!r}")


def fmt_fixed(value: int, places: int) -> str:
    """把定点整数格式化成固定小数位的十进制字符串，逐位精确、与平台无关。"""
    sign = "-" if value < 0 else ""
    q, r = divmod(abs(value), 10**places)
    if places == 0:
        return f"{sign}{q}"
    return f"{sign}{q}.{r:0{places}d}"


def fmt_px(value: int) -> str:
    """价格、数量（1e-8）。"""
    return fmt_fixed(value, 8)


def fmt_cash(value: int) -> str:
    """现金、手续费（1e-16）。"""
    return fmt_fixed(value, 16)


def cash_from_decimal(value: object, what: str) -> int:
    """配置里的现金金额（报价货币）→ 1e-16 定点整数。"""
    return parse_decimal(value, what) * SCALE


def bps_fee(notional_u: int, rate_bps_e8: int) -> int:
    """按基点费率计算手续费，向上取整到 1 个现金单位，只取整这一次（design §8.5）。"""
    return ceil_div(notional_u * rate_bps_e8, BPS_DEN)


__all__ = [
    "BPS_DEN",
    "CASH_SCALE",
    "SCALE",
    "bps_fee",
    "cash_from_decimal",
    "ceil_div",
    "fmt_cash",
    "fmt_fixed",
    "fmt_px",
    "parse_decimal",
]
