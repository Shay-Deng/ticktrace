"""按条数或时间攒批写入 ClickHouse，失败重试，积压有上限（design §6.1，参考 cryptofeed backend 的设计）。

积压超过上限时丢弃最旧的批次，但不丢数据：被丢批次里每一行的原始层位置交给 on_drop
写入重放日志，数据库恢复后从原始层重放（G2、G4）。
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import Any

from ticktrace import metrics

log = logging.getLogger(__name__)

InsertFn = Callable[[str, list[list[Any]], Sequence[str]], None]


class TableBatcher:
    def __init__(
        self,
        table: str,
        columns: Sequence[str],
        insert: InsertFn,
        *,
        max_rows: int = 5000,
        max_age: float = 1.0,
        max_pending: int = 200,
        pos_cols: tuple[int, int] | None = None,
        on_drop: Callable[[list[tuple[str, int]]], None] | None = None,
        backoff_initial: float = 0.5,
        backoff_max: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.table = table
        self.columns = tuple(columns)
        self.insert = insert
        self.max_rows = max_rows
        self.max_age = max_age
        self.max_pending = max_pending
        self.pos_cols = pos_cols
        self.on_drop = on_drop
        self.backoff_initial = backoff_initial
        self.backoff_max = backoff_max
        self.clock = clock
        self._buf: list[list[Any]] = []
        self._buf_since = 0.0
        self.pending: deque[list[list[Any]]] = deque()
        self.rows_written = 0
        self.batches_dropped = 0
        self.rows_dropped = 0
        self.insert_errors = 0
        self.healthy = True

    def add(self, rows: Sequence[list[Any]]) -> None:
        if not rows:
            return
        if not self._buf:
            self._buf_since = self.clock()
        self._buf.extend(rows)
        if len(self._buf) >= self.max_rows:
            self._cut()

    def tick(self) -> None:
        """时间到了就把缓冲切成一个批次。"""
        if self._buf and self.clock() - self._buf_since >= self.max_age:
            self._cut()

    def _cut(self) -> None:
        if self._buf:
            self.pending.append(self._buf)
            self._buf = []
        while len(self.pending) > self.max_pending:
            dropped = self.pending.popleft()
            self.batches_dropped += 1
            self.rows_dropped += len(dropped)
            metrics.QUEUE_DROPPED.labels(f"db:{self.table}").inc(len(dropped))
            if self.on_drop is not None and self.pos_cols is not None:
                fi, oi = self.pos_cols
                self.on_drop(sorted({(str(r[fi]), int(r[oi])) for r in dropped}))
        metrics.CH_PENDING_BATCHES.labels(self.table).set(len(self.pending))

    def flush_all(self) -> None:
        if self._buf:
            self._cut()

    async def run(self, stop: asyncio.Event) -> None:
        """写入循环：stop 后把剩余批次写完再退出（写不进去就交给 on_drop）。"""
        delay = self.backoff_initial
        while True:
            self.tick()
            if stop.is_set():
                self.flush_all()
            if not self.pending:
                if stop.is_set():
                    return
                await asyncio.sleep(0.05)
                continue
            batch = self.pending[0]
            t0 = time.perf_counter()
            try:
                await asyncio.to_thread(self.insert, self.table, batch, self.columns)
            except Exception as exc:
                self.insert_errors += 1
                self.healthy = False
                metrics.CH_ERRORS.labels(self.table).inc()
                log.warning("写入 %s 失败（%d 行），%.1f 秒后重试: %r", self.table, len(batch), delay, exc)
                if stop.is_set():
                    # 退出时写不进去：把剩余批次交给重放日志，避免丢失
                    self.max_pending = 0
                    self._cut()
                    return
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.backoff_max)
                continue
            delay = self.backoff_initial
            self.healthy = True
            self.pending.popleft()
            self.rows_written += len(batch)
            metrics.CH_ROWS.labels(self.table).inc(len(batch))
            metrics.CH_SECONDS.labels(self.table).observe(time.perf_counter() - t0)
            metrics.CH_PENDING_BATCHES.labels(self.table).set(len(self.pending))
