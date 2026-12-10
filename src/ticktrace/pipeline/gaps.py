"""tradeId 断档检测与回补（design §6.2，保证 G2）。

在线：TradeSeqTracker 逐笔检查 tradeId 是否 +1 递增。
离线：scan_day 在 ClickHouse 里用窗口函数找出一个交易日内的所有不连续区间。
回补：先让重放日志里的原始层记录入库，再查库确认缺口，仍缺的用 REST history-trades 分页补齐。
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from ticktrace import metrics
from ticktrace.core import Trade
from ticktrace.sources.okx.rest import OkxRest
from ticktrace.store.checksums import DAY_FILTER

log = logging.getLogger(__name__)

GAP_COLUMNS = (
    "exchange",
    "inst_id",
    "from_id",
    "to_id",
    "detected_by",
    "detected_at",
    "status",
    "filled_rows",
    "fill_method",
    "fill_seconds",
    "updated_at",
)


@dataclass(frozen=True, slots=True)
class Gap:
    inst_id: str
    start: int
    end: int
    detected_by: str
    detected_ns: int

    @property
    def size(self) -> int:
        return self.end - self.start + 1


@dataclass
class GapOutcome:
    gap: Gap
    status: str
    filled: int
    method: str
    seconds: float


def gap_row(g: Gap, status: str, filled: int, method: str, seconds: float) -> list[Any]:
    now = datetime.now(UTC)
    detected = datetime.fromtimestamp(g.detected_ns / 1e9, UTC)
    return ["okx", g.inst_id, g.start, g.end, g.detected_by, detected, status, filled, method, seconds, now]


class TradeSeqTracker:
    """每个交易对记住最后一个 tradeId。返回值：新断档，或 None。重复/乱序计数但不报断档。"""

    def __init__(self) -> None:
        self.last: dict[str, int] = {}
        self.dup_or_disorder: dict[str, int] = {}

    def seed(self, inst_id: str, last_id: int) -> None:
        self.last[inst_id] = last_id

    def observe(self, t: Trade, recv_ns: int) -> Gap | None:
        prev = self.last.get(t.inst_id)
        if prev is None:
            self.last[t.inst_id] = t.trade_id
            return None
        if t.trade_id <= prev:
            self.dup_or_disorder[t.inst_id] = self.dup_or_disorder.get(t.inst_id, 0) + 1
            metrics.TRADE_DUP_OR_DISORDER.labels(t.inst_id).inc()
            return None
        self.last[t.inst_id] = t.trade_id
        if t.trade_id == prev + 1:
            return None
        gap = Gap(t.inst_id, prev + 1, t.trade_id - 1, "online", recv_ns)
        metrics.GAPS.labels(t.inst_id).inc()
        metrics.GAP_MISSING.labels(t.inst_id).inc(gap.size)
        return gap


def scan_day(client: Any, inst_id: str, day: date) -> list[tuple[int, int]]:
    """离线扫描：返回一个交易日内缺失的 tradeId 区间 [(start, end), ...]。"""
    rows = client.query(
        "SELECT prev + 1, trade_id - 1 FROM ("
        " SELECT trade_id, lagInFrame(trade_id)"
        " OVER (ORDER BY trade_id ROWS BETWEEN 1 PRECEDING AND CURRENT ROW)"
        f" AS prev FROM trades FINAL WHERE {DAY_FILTER}"
        ") WHERE prev != 0 AND trade_id != prev + 1 ORDER BY trade_id",
        parameters={"exchange": "okx", "inst": inst_id, "day": day},
    ).result_rows
    return [(int(a), int(b)) for a, b in rows]


def present_counter(client: Any) -> Callable[[Gap], Awaitable[int]]:
    """生成 GapFiller 使用的查库函数（在工作线程里执行同步查询）。"""

    async def present(g: Gap) -> int:
        return await asyncio.to_thread(count_present, client, g.inst_id, g.start, g.end)

    return present


def count_present(client: Any, inst_id: str, start: int, end: int) -> int:
    return int(
        client.query(
            "SELECT uniqExact(trade_id) FROM trades WHERE exchange = 'okx' AND inst_id = {i:String} "
            "AND trade_id BETWEEN {a:UInt64} AND {b:UInt64}",
            parameters={"i": inst_id, "a": start, "b": end},
        ).result_rows[0][0]
    )


class GapFiller:
    """回补一个断档。

    present(gap) 返回库中该区间已有的 tradeId 个数；insert_trades 把成交写进标准层（写完才返回，
    便于随后查库确认）；replay_journal 先把重放日志里的原始层记录入库。
    """

    def __init__(
        self,
        rest: OkxRest,
        present: Callable[[Gap], Awaitable[int]],
        insert_trades: Callable[[list[Trade]], Awaitable[None]],
        replay_journal: Callable[[], Awaitable[int]],
        *,
        settle_seconds: float = 5.0,
        max_pages: int = 2000,
    ) -> None:
        self.rest = rest
        self._present = present
        self.insert_trades = insert_trades
        self.replay_journal = replay_journal
        self.settle_seconds = settle_seconds
        self.max_pages = max_pages

    async def fill(self, g: Gap) -> GapOutcome:
        t0 = time.perf_counter()
        # 等待正常写入路径落库，避免把还在缓冲里的成交当成缺失
        await asyncio.sleep(self.settle_seconds)
        replayed = await self.replay_journal()
        present = await self._present(g)
        if present >= g.size:
            method = "raw_replay" if replayed else "late_arrival"
            metrics.GAP_FILLED.labels(g.inst_id, method).inc(g.size)
            return GapOutcome(g, "filled", g.size, method, time.perf_counter() - t0)

        fetched: list[Trade] = []
        after = g.end + 1
        pages = 0
        while pages < self.max_pages:
            page = await self.rest.history_trades(g.inst_id, after)
            pages += 1
            if not page:
                break
            fetched.extend(t for t in page if g.start <= t.trade_id <= g.end)
            oldest = min(t.trade_id for t in page)
            if oldest <= g.start:
                break
            after = oldest
        if fetched:
            await self.insert_trades(fetched)
            metrics.GAP_FILLED.labels(g.inst_id, "rest").inc(len(fetched))
        present = await self._present(g)
        status = "filled" if present >= g.size else ("partial" if present else "unfillable")
        log.info(
            "断档 %s [%d,%d] 回补 %s，REST %d 页 %d 笔",
            g.inst_id,
            g.start,
            g.end,
            status,
            pages,
            len(fetched),
        )
        return GapOutcome(g, status, present, "rest", time.perf_counter() - t0)
