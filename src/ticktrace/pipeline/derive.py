"""派生层：由标准层逐笔成交生成 1 分钟 K 线（design §5.3）。

按交易对、交易日整日重算；candles_1m 以 (exchange, inst_id, ts) 为键、built_at 为版本，
重算即覆盖，可重复执行。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from ticktrace.store.checksums import DAY_FILTER

BUILD_SQL = f"""
INSERT INTO candles_1m (exchange, inst_id, ts, open, high, low, close, volume, trades, first_id, last_id)
SELECT exchange, inst_id, toStartOfMinute(exch_ts) AS minute,
       argMin(price, trade_id), max(price), min(price), argMax(price, trade_id),
       sum(toDecimal128(size, 8)), count(), min(trade_id), max(trade_id)
FROM trades FINAL
WHERE {DAY_FILTER}
GROUP BY exchange, inst_id, minute
"""

# 交易日（UTC+8）内的 K 线：K 线起点按 UTC 存储，交易日边界正好落在整分钟上
CANDLE_DAY = (
    "exchange = {exchange:String} AND inst_id = {inst:String} AND toDate(ts, 'Asia/Shanghai') = {day:Date}"
)


@dataclass(frozen=True)
class CandleReport:
    inst_id: str
    day: str
    candles: int
    trades_in_candles: int
    trades_in_day: int
    volume_matches: bool

    @property
    def consistent(self) -> bool:
        return self.trades_in_candles == self.trades_in_day and self.volume_matches

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"consistent": self.consistent}


def build_candles_day(client: Any, inst_id: str, day: date) -> CandleReport:
    params = {"exchange": "okx", "inst": inst_id, "day": day}
    client.command(BUILD_SQL, parameters=params)
    c = client.query(
        f"SELECT count(), sum(trades), toString(sum(volume)) FROM candles_1m FINAL WHERE {CANDLE_DAY}",
        parameters=params,
    ).result_rows[0]
    t = client.query(
        f"SELECT count(), toString(sum(toDecimal128(size, 8))) FROM trades FINAL WHERE {DAY_FILTER}",
        parameters=params,
    ).result_rows[0]
    return CandleReport(inst_id, day.isoformat(), int(c[0]), int(c[1]), int(t[0]), str(c[2]) == str(t[1]))
