"""与行顺序无关的校验和（design §5.4，保证 G1、G4）。

用 sumWithOverflow(cityHash64(...)) 而不是 XOR：XOR 下两条相同的行会互相抵消，掩盖重复。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

CONTENT_COLS = "inst_id, trade_id, toString(price), toString(size), side, exch_ts"
LINEAGE_COLS = CONTENT_COLS + ", source, raw_file, raw_offset, recv_ts"
DAY_FILTER = (
    "exchange = {exchange:String} AND inst_id = {inst:String} "
    "AND toDate(exch_ts, 'Asia/Shanghai') = {day:Date}"
)


@dataclass(frozen=True, slots=True)
class TradeChecksum:
    """某交易对某交易日的成交校验和。physical_* 为不加 FINAL 的物理行数（含未合并的重复）。"""

    rows: int
    volume: str
    min_id: int
    max_id: int
    content: int
    lineage: int
    physical_rows: int
    physical_unique: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def same_content(self, other: TradeChecksum) -> bool:
        return (self.rows, self.volume, self.min_id, self.max_id, self.content) == (
            other.rows,
            other.volume,
            other.min_id,
            other.max_id,
            other.content,
        )


def trade_checksum(client: Any, inst_id: str, day: date, *, exchange: str = "okx") -> TradeChecksum:
    params = {"exchange": exchange, "inst": inst_id, "day": day}
    final = client.query(
        f"SELECT count(), toString(sum(size)), min(trade_id), max(trade_id), "
        f"sumWithOverflow(cityHash64({CONTENT_COLS})), sumWithOverflow(cityHash64({LINEAGE_COLS})) "
        f"FROM trades FINAL WHERE {DAY_FILTER}",
        parameters=params,
    ).result_rows[0]
    physical = client.query(
        f"SELECT count(), uniqExact(trade_id) FROM trades WHERE {DAY_FILTER}", parameters=params
    ).result_rows[0]
    rows = int(final[0])
    return TradeChecksum(
        rows=rows,
        volume=str(final[1]) if rows else "0",
        min_id=int(final[2]) if rows else 0,
        max_id=int(final[3]) if rows else 0,
        content=int(final[4]),
        lineage=int(final[5]),
        physical_rows=int(physical[0]),
        physical_unique=int(physical[1]),
    )
