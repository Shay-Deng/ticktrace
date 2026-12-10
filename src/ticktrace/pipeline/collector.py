"""实时采集器（design §6.1～§6.3）。

数据流：WS 接收 → 写原始层 → Q1 → 处理协程（解析、断档检测、订单簿重建与校验）→ 各表攒批 → ClickHouse。
接收协程不阻塞在 Q1 上：Q1 满时丢弃内存消息并把原始层位置写进重放日志。
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import signal
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from prometheus_client import start_http_server

from ticktrace import metrics
from ticktrace.book.l2 import BookStatus, OrderBook
from ticktrace.book.verify import BookVerifier, RefResult
from ticktrace.config import Settings
from ticktrace.core import BookMsg, Lineage, Source, Trade, from_scaled
from ticktrace.pipeline.gaps import GAP_COLUMNS, Gap, GapFiller, TradeSeqTracker, gap_row, present_counter
from ticktrace.pipeline.journal import ReplayJournal
from ticktrace.raw.store import RawPos, RawRecord, RawWriter, read_at, recover_parts, seal_part
from ticktrace.sources.okx.parse import Control, parse_ws
from ticktrace.sources.okx.rest import OkxRest
from ticktrace.sources.okx.ws import BUSINESS_URL, PUBLIC_URL, WsSession
from ticktrace.store.batcher import TableBatcher
from ticktrace.store.clickhouse import connect
from ticktrace.store.rows import BOOK_COLUMNS, TRADE_COLUMNS, book_rows, ms_to_dt, ns_to_dt, trade_row

log = logging.getLogger(__name__)

L1_COLUMNS = ("exchange", "inst_id", "seq_id", "exch_ts", "recv_ts", "bid_px", "bid_sz", "ask_px", "ask_sz")
CHECK_COLUMNS = (
    "ts",
    "inst_id",
    "check_type",
    "seq_id",
    "checks",
    "passed",
    "unmatched",
    "detail",
    "conn_id",
)
RESYNC_COLUMNS = ("ts", "inst_id", "reason", "last_seq", "detail", "conn_id")
EVENT_COLUMNS = ("ts", "kind", "conn_id", "detail", "duration_ms")
CLOCK_COLUMNS = ("ts", "offset_ms", "rtt_ms")


@dataclass
class CollectorConfig:
    queue_max: int = 50_000
    batch_rows: int = 5000
    batch_age: float = 1.0
    max_pending_batches: int = 200
    rest_book_interval: float = 60.0
    rest_book_depth: int = 50
    clock_interval: float = 300.0
    books5_agg_seconds: float = 10.0
    resync_min_interval: float = 3.0
    replay_interval: float = 30.0
    gap_settle_seconds: float = 5.0
    raw_rotate_seconds: float = 900.0


@dataclass
class _Books5Agg:
    checks: int = 0
    passed: int = 0
    unmatched: int = 0
    last_seq: int = 0
    fail_detail: list[str] = field(default_factory=list)


class Collector:
    def __init__(
        self,
        settings: Settings,
        cfg: CollectorConfig | None = None,
        *,
        public_url: str = PUBLIC_URL,
        business_url: str = BUSINESS_URL,
        rest_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self.cfg = cfg or CollectorConfig()
        # 地址和 REST 客户端可替换，集成测试用本地仿交易所
        self.public_url = public_url
        self.business_url = business_url
        self.rest_client = rest_client
        self.raw_root = settings.paths.raw
        self.stop = asyncio.Event()
        self.q1: asyncio.Queue[tuple[str, int, str, RawPos]] = asyncio.Queue(self.cfg.queue_max)
        self.journal = ReplayJournal(settings.paths.state / "replay_journal.jsonl")
        self.writers: dict[str, RawWriter] = {}
        self.books: dict[str, OrderBook] = {i: OrderBook(i) for i in settings.book_insts}
        self.verifiers: dict[str, BookVerifier] = {i: BookVerifier(i) for i in settings.book_insts}
        self.books5: dict[str, _Books5Agg] = defaultdict(_Books5Agg)
        self.last_resync: dict[str, float] = {}
        self.tracker = TradeSeqTracker()
        self.gap_queue: asyncio.Queue[Gap] = asyncio.Queue()
        self.counters: dict[str, int] = defaultdict(int)
        self.sessions: dict[str, WsSession] = {}
        self._batchers: dict[str, TableBatcher] = {}
        self._query_client: Any = None
        self._insert_client: Any = None
        self.rest: OkxRest
        # 故障注入开关（design §11）：处理入口复制、丢弃、重排报文
        self.fault: dict[str, int] = {}

    # ---------- 初始化 ----------

    def _writer(self, group: str, prefix: str) -> RawWriter:
        w = RawWriter(self.raw_root, group, prefix, rotate_seconds=self.cfg.raw_rotate_seconds)
        self.writers[group] = w
        return w

    def _batcher(
        self, table: str, columns: tuple[str, ...], pos_cols: tuple[int, int] | None
    ) -> TableBatcher:
        client = connect(self.settings.clickhouse)

        def insert(tbl: str, rows: list[list[Any]], cols: Any) -> None:
            client.insert(tbl, rows, column_names=list(cols))

        b = TableBatcher(
            table,
            columns,
            insert,
            max_rows=self.cfg.batch_rows,
            max_age=self.cfg.batch_age,
            max_pending=self.cfg.max_pending_batches,
            pos_cols=pos_cols,
            on_drop=lambda pos: self.journal.add(pos, f"db_backlog:{table}"),
        )
        self._batchers[table] = b
        return b

    def _setup(self) -> None:
        sealed = recover_parts(self.raw_root)
        if sealed:
            log.info("启动时封存残留活动段 %d 个", len(sealed))
        self._query_client = connect(self.settings.clickhouse)
        self._insert_client = connect(self.settings.clickhouse)
        self._writer("okx/ws/business", "business")
        self._writer("okx/ws/public", "public")
        self.rest = OkxRest(self._writer("okx/rest", "rest"), client=self.rest_client)
        ti, oi = TRADE_COLUMNS.index("raw_file"), TRADE_COLUMNS.index("raw_offset")
        bi, bo = BOOK_COLUMNS.index("raw_file"), BOOK_COLUMNS.index("raw_offset")
        self.trades_b = self._batcher("trades", TRADE_COLUMNS, (ti, oi))
        self.books_b = self._batcher("book_deltas", BOOK_COLUMNS, (bi, bo))
        self.l1_b = self._batcher("book_l1", L1_COLUMNS, None)
        self.checks_b = self._batcher("book_checks", CHECK_COLUMNS, None)
        self.resync_b = self._batcher("book_resyncs", RESYNC_COLUMNS, None)
        self.events_b = self._batcher("collector_events", EVENT_COLUMNS, None)
        self.gaps_b = self._batcher("gaps", GAP_COLUMNS, None)
        self.clock_b = self._batcher("clock_offsets", CLOCK_COLUMNS, None)
        self.filler = GapFiller(
            self.rest,
            present_counter(self._query_client),
            self._insert_trades_now,
            self.replay_journal,
            settle_seconds=self.cfg.gap_settle_seconds,
        )
        self._seed_tracker()
        self.sessions["business"] = WsSession(
            "business",
            self.business_url,
            [{"channel": "trades-all", "instId": i} for i in self.settings.trade_insts],
            self.on_text,
            self.on_event,
        )
        self.sessions["public"] = WsSession(
            "public",
            self.public_url,
            [{"channel": c, "instId": i} for i in self.settings.book_insts for c in ("books", "books5")],
            self.on_text,
            self.on_event,
        )

    def _seed_tracker(self) -> None:
        """用库里最近一天的最大 tradeId 初始化：进程重启期间漏掉的成交会作为断档被补齐。"""
        since = datetime.now(UTC) - timedelta(days=2)
        for inst in self.settings.trade_insts:
            row = self._query_client.query(
                "SELECT max(trade_id), count() FROM trades WHERE exchange='okx' AND inst_id={i:String} "
                "AND exch_ts >= {t:DateTime64(3)}",
                parameters={"i": inst, "t": since},
            ).result_rows[0]
            if int(row[1]) > 0:
                self.tracker.seed(inst, int(row[0]))
                log.info("%s 从库中最大 tradeId %d 继续", inst, int(row[0]))

    # ---------- 接收：先写原始层，再入队 ----------

    def on_text(self, conn_id: str, recv_ns: int, text: str) -> None:
        group = "okx/ws/business" if conn_id.startswith("business") else "okx/ws/public"
        pos = self.writers[group].append(RawRecord(recv_ns, conn_id, text))
        metrics.RAW_BYTES.labels(group).inc(len(text))
        try:
            self.q1.put_nowait((conn_id, recv_ns, text, pos))
        except asyncio.QueueFull:
            self.counters["q1_dropped"] += 1
            metrics.QUEUE_DROPPED.labels("process").inc()
            self.journal.add([(pos.raw_file, pos.offset)], "queue_full")

    def on_event(self, kind: str, conn_id: str, detail: str, duration_ms: float) -> None:
        self.counters[f"event_{kind}"] += 1
        self.events_b.add([[datetime.now(UTC), kind, conn_id, detail, duration_ms]])
        log.info("连接事件 %s %s %s %.0fms", kind, conn_id, detail, duration_ms)
        if kind == "connect" and conn_id.startswith("public") and self.sessions["public"].stats.connects > 1:
            # 公共连接重连：服务端会推送新快照，本地簿按重同步处理并计数
            for inst, book in self.books.items():
                self.counters["resync_reconnect"] += 1
                metrics.BOOK_RESYNC.labels(inst, "reconnect").inc()
                self.resync_b.add([[datetime.now(UTC), inst, "reconnect", book.seq_id, "", conn_id]])
                book.reset()
                self.verifiers[inst].clear()

    # ---------- 处理 ----------

    async def process_loop(self) -> None:
        while not (self.stop.is_set() and self.q1.empty()):
            try:
                item = await asyncio.wait_for(self.q1.get(), timeout=0.5)
            except TimeoutError:
                continue
            metrics.QUEUE_DEPTH.labels("process").set(self.q1.qsize())
            try:
                await self.handle(*item)
            except Exception:
                self.counters["process_errors"] += 1
                log.exception("处理报文失败，位置 %s", item[3])

    async def handle(self, conn_id: str, recv_ns: int, text: str, pos: RawPos) -> None:
        lin = Lineage(Source.WS, conn_id, pos.raw_file, pos.offset)
        out = parse_ws(text, recv_ns, lin)
        if isinstance(out, Control):
            if out.kind not in ("pong", "subscribe", "unsubscribe"):
                self.on_event(
                    f"ws_{out.kind}", conn_id, json.dumps(out.payload, ensure_ascii=False)[:500], 0.0
                )
            return
        if isinstance(out, list):
            self._on_trades(out, recv_ns)
            return
        await self._on_book(out, conn_id)

    def _on_trades(self, trades: list[Trade], recv_ns: int) -> None:
        rows = []
        for t in trades:
            metrics.WS_MESSAGES.labels("business", "trades-all").inc()
            metrics.LATENCY_MS.labels(t.inst_id, "trades-all").observe(recv_ns / 1e6 - t.exch_ts_ms)
            gap = self.tracker.observe(t, recv_ns)
            if gap is not None:
                self.counters["gaps"] += 1
                self.gaps_b.add([gap_row(gap, "open", 0, "", 0.0)])
                self.gap_queue.put_nowait(gap)
            rows.append(trade_row(t, ""))
        self.trades_b.add(rows)

    async def _on_book(self, m: BookMsg, conn_id: str) -> None:
        metrics.WS_MESSAGES.labels("public", m.channel).inc()
        if m.channel == "books5":
            self._check_books5(m, conn_id)
            return
        metrics.LATENCY_MS.labels(m.inst_id, "books").observe(m.recv_ns / 1e6 - m.exch_ts_ms)
        self.books_b.add(book_rows(m, ""))
        book = self.books.get(m.inst_id)
        if book is None:
            return
        res = book.apply(m)
        if res.deleted_missing:
            self.counters["book_delete_missing"] += res.deleted_missing
        if res.status is BookStatus.SEQ_RESET:
            self.counters["book_seq_reset"] += 1
        if res.healthy:
            self.verifiers[m.inst_id].record(book)
            bid, ask = book.best_bid(), book.best_ask()
            if bid is not None and ask is not None and res.status is not BookStatus.HEARTBEAT:
                self.l1_b.add(
                    [
                        [
                            "okx",
                            m.inst_id,
                            m.seq_id,
                            ms_to_dt(m.exch_ts_ms),
                            ns_to_dt(m.recv_ns),
                            from_scaled(bid.px),
                            from_scaled(bid.sz),
                            from_scaled(ask.px),
                            from_scaled(ask.sz),
                        ]
                    ]
                )
            return
        if res.status is BookStatus.NOT_SYNCED:
            # 已在等待新快照，不重复触发
            return
        await self.resync(m.inst_id, res.status.value, f"seq={m.seq_id} prev={m.prev_seq_id}", conn_id)

    def _check_books5(self, m: BookMsg, conn_id: str) -> None:
        ver = self.verifiers.get(m.inst_id)
        if ver is None:
            return
        r = ver.check(m, 5)
        agg = self.books5[m.inst_id]
        agg.checks += 1
        agg.last_seq = m.seq_id
        metrics.BOOK_CHECKS.labels(m.inst_id, "ref_books5", r.value).inc()
        if r is RefResult.PASS:
            agg.passed += 1
        elif r is RefResult.UNMATCHED:
            agg.unmatched += 1
        else:
            agg.fail_detail.append(ver.last_diff)
            self.counters["books5_fail"] += 1
            asyncio.get_running_loop().create_task(
                self.resync(m.inst_id, "ref_books5", ver.last_diff, conn_id)
            )

    async def resync(self, inst_id: str, reason: str, detail: str, conn_id: str) -> None:
        """重订阅 books 拿新快照（design §6.3）。同一交易对最少间隔 resync_min_interval 秒。"""
        now = time.monotonic()
        if now - self.last_resync.get(inst_id, -1e9) < self.cfg.resync_min_interval:
            self.counters["resync_suppressed"] += 1
            return
        self.last_resync[inst_id] = now
        book = self.books[inst_id]
        last_seq = book.seq_id
        book.reset()
        self.verifiers[inst_id].clear()
        self.counters[f"resync_{reason}"] += 1
        metrics.BOOK_RESYNC.labels(inst_id, reason).inc()
        self.resync_b.add([[datetime.now(UTC), inst_id, reason, last_seq, detail[:1000], conn_id]])
        log.warning("订单簿重同步 %s 原因 %s %s", inst_id, reason, detail[:200])
        # 连接断开时重连会自动重新订阅并推送快照，所以这里忽略连接错误
        with contextlib.suppress(ConnectionError):
            await self.sessions["public"].resubscribe([{"channel": "books", "instId": inst_id}])

    # ---------- 后台任务 ----------

    async def flush_loop(self) -> None:
        while not self.stop.is_set():
            await asyncio.sleep(0.1)
            for group, w in self.writers.items():
                if w.maybe_flush():
                    part = w.rotate()
                    if part is not None:
                        await asyncio.to_thread(seal_part, self.raw_root, part)
                        metrics.RAW_SEALED.labels(group).inc()

    async def books5_flush_loop(self) -> None:
        """books5 比对按时间窗聚合成一行写入 book_checks；退出前再写一次，不丢最后一个窗口。"""
        while not self.stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.stop.wait(), timeout=self.cfg.books5_agg_seconds)
            self._flush_books5()

    def _flush_books5(self) -> None:
        now = datetime.now(UTC)
        for inst, agg in list(self.books5.items()):
            if agg.checks:
                detail = " | ".join(agg.fail_detail[:3])
                self.checks_b.add(
                    [
                        [
                            now,
                            inst,
                            "ref_books5",
                            agg.last_seq,
                            agg.checks,
                            agg.passed,
                            agg.unmatched,
                            detail,
                            "",
                        ]
                    ]
                )
            self.books5[inst] = _Books5Agg()

    async def rest_book_loop(self) -> None:
        while not self.stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.stop.wait(), timeout=self.cfg.rest_book_interval)
            if self.stop.is_set():
                return
            for inst, ver in self.verifiers.items():
                try:
                    ref = await self.rest.books(inst, self.cfg.rest_book_depth)
                except Exception as exc:
                    log.warning("REST 订单簿快照失败: %r", exc)
                    continue
                r = ver.check(ref, self.cfg.rest_book_depth)
                metrics.BOOK_CHECKS.labels(inst, "ref_rest", r.value).inc()
                self.checks_b.add(
                    [
                        [
                            datetime.now(UTC),
                            inst,
                            "ref_rest",
                            ref.seq_id,
                            1,
                            int(r is RefResult.PASS),
                            int(r is RefResult.UNMATCHED),
                            ver.last_diff if r is RefResult.FAIL else "",
                            ref.lineage.conn_id,
                        ]
                    ]
                )
                if r is RefResult.FAIL:
                    await self.resync(inst, "ref_rest", ver.last_diff, "rest")

    async def clock_loop(self) -> None:
        while not self.stop.is_set():
            try:
                s = await self.rest.server_time()
                metrics.CLOCK_OFFSET_MS.set(s.offset_ms)
                self.clock_b.add([[datetime.now(UTC), s.offset_ms, s.rtt_ms]])
            except Exception as exc:
                log.warning("时钟偏差采样失败: %r", exc)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.stop.wait(), timeout=self.cfg.clock_interval)

    async def gap_loop(self) -> None:
        while not (self.stop.is_set() and self.gap_queue.empty()):
            try:
                gap = await asyncio.wait_for(self.gap_queue.get(), timeout=0.5)
            except TimeoutError:
                continue
            try:
                out = await self.filler.fill(gap)
            except Exception:
                log.exception("回补断档失败 %s", gap)
                self.gaps_b.add([gap_row(gap, "open", 0, "error", 0.0)])
                continue
            self.counters[f"gap_{out.status}"] += 1
            self.gaps_b.add([gap_row(gap, out.status, out.filled, out.method, round(out.seconds, 3))])

    async def _insert_trades_now(self, trades: list[Trade]) -> None:
        rows = [trade_row(t, "gapfill") for t in trades]
        await asyncio.to_thread(self._insert_client.insert, "trades", rows, column_names=list(TRADE_COLUMNS))

    async def replay_journal(self) -> int:
        """把重放日志中的原始层记录解析入库。数据库仍不可用时保留日志等待下次。"""
        items = self.journal.take()
        if not items:
            return 0
        trade_rows: list[list[Any]] = []
        delta_rows: list[list[Any]] = []
        for raw_file, offset, _ in items:
            rec = await asyncio.to_thread(read_at, self.raw_root, raw_file, offset)
            out = parse_ws(rec.text, rec.recv_ns, Lineage(Source.WS, rec.conn_id, raw_file, offset))
            if isinstance(out, list):
                trade_rows.extend(trade_row(t, "replay") for t in out)
            elif isinstance(out, BookMsg) and out.channel == "books":
                delta_rows.extend(book_rows(out, "replay"))
        try:
            if trade_rows:
                await asyncio.to_thread(
                    self._insert_client.insert, "trades", trade_rows, column_names=list(TRADE_COLUMNS)
                )
            if delta_rows:
                await asyncio.to_thread(
                    self._insert_client.insert, "book_deltas", delta_rows, column_names=list(BOOK_COLUMNS)
                )
        except Exception as exc:
            log.warning("重放日志写库失败，稍后重试: %r", exc)
            return 0
        self.journal.done()
        metrics.REPLAYED.labels("journal").inc(len(items))
        self.counters["replayed"] += len(items)
        return len(items)

    async def replay_loop(self) -> None:
        while not self.stop.is_set():
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.stop.wait(), timeout=self.cfg.replay_interval)
            if self.journal.pending() and all(b.healthy for b in self._batchers.values()):
                await self.replay_journal()

    async def fault_loop(self) -> None:
        """故障注入控制文件：data/state/fault.json，内容如 {"kill_ws": "business"}（design §11）。"""
        path: Path = self.settings.paths.state / "fault.json"
        while not self.stop.is_set():
            await asyncio.sleep(1.0)
            if not path.exists():
                continue
            try:
                cmd = json.loads(path.read_text())
            finally:
                path.unlink(missing_ok=True)
            target = cmd.get("kill_ws")
            if target in self.sessions:
                self.on_event("fault_kill_ws", self.sessions[target].conn_id, target, 0.0)
                self.sessions[target].kill_requested.set()

    # ---------- 运行 ----------

    async def run(self, duration: float | None = None) -> dict[str, Any]:
        self._setup()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, self.stop.set)
        if self.settings.metrics_port:
            start_http_server(self.settings.metrics_port)
        started = time.time()
        batch_tasks = [asyncio.create_task(b.run(self.stop)) for b in self._batchers.values()]
        tasks = [asyncio.create_task(s.run(self.stop)) for s in self.sessions.values()] + [
            asyncio.create_task(c)
            for c in (
                self.process_loop(),
                self.flush_loop(),
                self.books5_flush_loop(),
                self.rest_book_loop(),
                self.clock_loop(),
                self.gap_loop(),
                self.replay_loop(),
                self.fault_loop(),
            )
        ]
        if duration is not None:
            loop.call_later(duration, self.stop.set)
        await self.stop.wait()
        log.info("停止中：排空队列、写完批次、封存原始段")
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(*batch_tasks, return_exceptions=True)
        for w in self.writers.values():
            w.close()
        await self.rest.aclose()
        summary = {
            "seconds": round(time.time() - started, 1),
            "counters": dict(self.counters),
            "rows_written": {t: b.rows_written for t, b in self._batchers.items()},
            "rows_dropped": {t: b.rows_dropped for t, b in self._batchers.items()},
            "ws": {
                n: {
                    "connects": s.stats.connects,
                    "disconnects": s.stats.disconnects,
                    "recovery_seconds": s.stats.recovery_seconds,
                }
                for n, s in self.sessions.items()
            },
            "dup_or_disorder": self.tracker.dup_or_disorder,
        }
        log.info("采集结束 %s", json.dumps(summary, ensure_ascii=False))
        return summary
