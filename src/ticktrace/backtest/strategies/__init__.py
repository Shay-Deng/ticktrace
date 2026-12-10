"""示例策略注册表：配置里的 ``strategy.name`` → 构造函数。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ticktrace.backtest.strategies import ma_cross, market_maker
from ticktrace.backtest.strategy import Strategy

REGISTRY: dict[str, Callable[[dict[str, Any]], Strategy]] = {
    "market_maker": market_maker.build,
    "ma_cross": ma_cross.build,
}


def build_strategy(name: str, params: dict[str, Any]) -> Strategy:
    try:
        factory = REGISTRY[name]
    except KeyError:
        raise ValueError(f"未知策略: {name!r}，可选: {sorted(REGISTRY)}") from None
    return factory(params)
